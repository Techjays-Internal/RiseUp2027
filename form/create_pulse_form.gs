/**
 * TEAM PULSE - one script per team. Each PM makes their own copy.
 *
 * ONE-TIME SETUP (about 3 minutes)
 * 1. script.google.com > New project > paste this file.
 * 2. Fill in the SETTINGS block below.
 * 3. Run setup()  -> creates your team's form + response sheet, logs both links.
 *
 * EVERY SPRINT (one click, or schedule it later)
 * 4. Run startPulse() on the last day of the sprint. It:
 *      - opens the form and emails the link to your team
 *      - sends one reminder after REMIND_AFTER_HOURS if not everyone has answered
 *      - closes the form after CLOSE_AFTER_HOURS, or as soon as everyone has answered
 *      - copies that sprint's answers into its own tab ("Sprint 7")
 *      - adds one row of averages to the "Summary" tab (this is what the dashboard reads)
 *
 * ANONYMITY: no names or emails are collected. Reminders go to the whole team,
 * because the script only knows how many people answered, never who.
 */

// ---------- SETTINGS (edit these) ----------
var SQUAD_NAME = 'My Squad';
var TEAM_EMAILS = 'team-group@yourcompany.com';   // a Google Group, or comma-separated emails
var TEAM_SIZE = 8;                                 // to know when everyone has answered
var REMIND_AFTER_HOURS = 24;
var CLOSE_AFTER_HOURS = 48;
// -------------------------------------------

var QUESTIONS = [
  ['Burnout', 'I can manage my workload without giving up my personal time.'],
  ['Disengagement', 'When I raise a risk or an idea, it is heard and acted on.'],
  ['Role clarity', "I'm clear on what's expected of me in my current role, and it matches what I was told when I joined or when my role last changed."],
  ['Friction', "I'm brought in early enough to do my part well."],
  ['Focus', "I know what our sprint is meant to achieve, and it doesn't keep changing midway."]
];
var ROTATING = [
  ['Recognition', 'In the last two weeks, I was recognised for good work.'],
  ['Support', 'When I am blocked, I get help quickly.'],
  ['Say in how we work', 'The team has a real say in how we plan and do our work.']
];
var P = PropertiesService.getScriptProperties();

function setup() {
  var form = FormApp.create('Team Pulse - ' + SQUAD_NAME + ' (anonymous, 2 minutes)');
  form.setDescription('Anonymous. No names or emails are collected. Results are only shown for the whole squad.');
  form.setCollectEmail(false);
  form.setAllowResponseEdits(false);
  form.setShowLinkToRespondAgain(false);
  QUESTIONS.forEach(function (q) { scale_(form, q[1], true); });
  scale_(form, ROTATING[0][1], false);                 // replaced each sprint by startPulse()
  form.addParagraphTextItem().setTitle("Optional: what's one thing that would make next sprint better?");
  form.setAcceptingResponses(false);

  var ss = SpreadsheetApp.create('Team Pulse - ' + SQUAD_NAME + ' - responses');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());
  var sum = ss.insertSheet('Summary');
  sum.appendRow(['squad', 'sprint', 'closed_on', 'team_size', 'responses', 'response_pct',
                 'q_workload', 'q_risk_heard', 'q_role_clarity', 'q_brought_in_early', 'q_goal_clear',
                 'rotating_topic', 'q_rotating', 'comments']);
  P.setProperties({ formId: form.getId(), sheetId: ss.getId(), sprint: '0' });
  Logger.log('Form (share link): ' + form.getPublishedUrl());
  Logger.log('Responses sheet: ' + ss.getUrl());
}

function startPulse() {
  var form = FormApp.openById(P.getProperty('formId'));
  var sprint = Number(P.getProperty('sprint')) + 1;
  var rot = ROTATING[(sprint - 1) % ROTATING.length];
  form.getItems(FormApp.ItemType.SCALE)[QUESTIONS.length].setTitle(rot[1]);   // rotate question 6
  form.setTitle('Team Pulse - ' + SQUAD_NAME + ' - Sprint ' + sprint + ' (anonymous, 2 minutes)');
  form.setAcceptingResponses(true);
  P.setProperties({ sprint: String(sprint), startedAt: String(Date.now()), rotTopic: rot[0], reminded: 'no' });

  MailApp.sendEmail(TEAM_EMAILS, 'Sprint ' + sprint + ' pulse: 2 minutes, anonymous',
    'Hi team,\n\nPlease share how this sprint felt. It is anonymous and takes 2 minutes:\n' +
    form.getPublishedUrl() + '\n\nThank you!');

  clearTriggers_();
  ScriptApp.newTrigger('checkPulse_').timeBased().everyHours(1).create();
  Logger.log('Pulse for Sprint ' + sprint + ' is open.');
}

function checkPulse_() {
  var form = FormApp.openById(P.getProperty('formId'));
  var hours = (Date.now() - Number(P.getProperty('startedAt'))) / 36e5;
  var n = responses_(form).length;
  if (n >= TEAM_SIZE || hours >= CLOSE_AFTER_HOURS) return closePulse();
  if (hours >= REMIND_AFTER_HOURS && P.getProperty('reminded') === 'no') {
    MailApp.sendEmail(TEAM_EMAILS, 'Reminder: sprint pulse closes soon',
      n + ' of ' + TEAM_SIZE + ' have answered. If you have not yet, it takes 2 minutes:\n' + form.getPublishedUrl());
    P.setProperty('reminded', 'yes');
  }
}

function closePulse() {
  var form = FormApp.openById(P.getProperty('formId'));
  form.setAcceptingResponses(false);
  clearTriggers_();
  var sprint = P.getProperty('sprint');
  var rs = responses_(form);
  var ss = SpreadsheetApp.openById(P.getProperty('sheetId'));

  var items = form.getItems();
  var titles = items.map(function (i) { return i.getTitle(); });
  var byTitle = function (r) { var m = {}; r.getItemResponses().forEach(function (x) { m[x.getItem().getTitle()] = x.getResponse(); }); return m; };
  var rows = rs.map(byTitle);

  var tab = ss.getSheetByName('Sprint ' + sprint) || ss.insertSheet('Sprint ' + sprint);
  tab.clear();
  tab.appendRow(['submitted'].concat(titles));
  rs.forEach(function (r, k) { tab.appendRow([r.getTimestamp()].concat(titles.map(function (t) { return rows[k][t] || ''; }))); });

  var avg = function (k) {
    var v = rows.map(function (m) { return Number(m[titles[k]]); }).filter(function (x) { return x > 0; });
    return v.length ? Math.round(10 * v.reduce(function (a, b) { return a + b; }, 0) / v.length) / 10 : '';
  };
  var comments = rows.map(function (m) { return m[titles[titles.length - 1]] || ''; }).filter(String).join(' | ');
  ss.getSheetByName('Summary').appendRow([SQUAD_NAME, 'S' + sprint, new Date(), TEAM_SIZE, rs.length,
    Math.round(100 * rs.length / TEAM_SIZE), avg(0), avg(1), avg(2), avg(3), avg(4),
    P.getProperty('rotTopic'), avg(5), comments]);
  form.deleteAllResponses();     // the next sprint starts clean; answers live on in the sprint tab
  Logger.log('Sprint ' + sprint + ' closed with ' + rs.length + ' responses.');
}

function responses_(form) {
  var since = new Date(Number(P.getProperty('startedAt') || 0));
  return form.getResponses(since);
}
function scale_(form, title, required) {
  return form.addScaleItem().setTitle(title).setBounds(1, 5)
    .setLabels('Strongly disagree', 'Strongly agree').setRequired(required);
}
function clearTriggers_() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'checkPulse_') ScriptApp.deleteTrigger(t);
  });
}
