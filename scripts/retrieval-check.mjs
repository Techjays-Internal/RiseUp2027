// Measures symptom search without calling the model: for each customer phrasing, is the right
// symptom entry in the top 3, and is it first? Run both ways to compare:
//   node scripts/retrieval-check.mjs                      meaning + keywords
//   VECTOR_SEARCH=off node scripts/retrieval-check.mjs    keywords only
import { runTool } from '../src/tools.mjs';
import { vectorSearchOn } from '../src/db.mjs';

// Written the way customers talk, not copied from the keywords in data/symptoms.json.
const CASES = [
  ['When I stop at a signal there is a horrible scraping sound from the front', ['SYM-BRAKE-NOISE']],
  ['The pedal goes almost to the floor before the car slows down', ['SYM-BRAKE-SOFT']],
  ['It has no power going uphill and an orange light came on', ['SYM-POWER-LOSS', 'SYM-DPF-LIGHT']],
  ['Cabin does not get cold even at full blast in the afternoon', ['SYM-AC-WEAK']],
  ['Above 80 on the highway the wheel in my hands starts trembling', ['SYM-VIBRATION']],
  ['Every time I go over a speed breaker something goes thak from the front', ['SYM-KNOCK', 'SYM-CLUNK-LOOSE']],
  ['The whole car shudders while waiting in traffic, feels like it will switch off', ['SYM-ENGINE-SHAKE', 'SYM-IDLE-AC']],
  ['The needle climbs towards H in slow traffic', ['SYM-TEMP']],
  ['A red battery picture is glowing on the meter', ['SYM-BATTERY']],
  ['ABS lamp stays lit after starting', ['SYM-ABS']],
  ['In the morning it takes five or six tries before the engine catches', ['SYM-HARD-START', 'SYM-DIESEL-START']],
  ['The engine just died while I was driving on the main road', ['SYM-STALL']],
  ['If I leave the steering the car wanders towards the divider', ['SYM-PULL', 'SYM-VIBRATION']],
  ['Parking has become a workout, the wheel is very stiff', ['SYM-STEER-HEAVY']],
  ['When I slow down from high speed the steering wobbles', ['SYM-BRAKE-SHAKE']],
  ['The car keeps bobbing up and down after a pothole', ['SYM-BOUNCY']],
  ['Inner edge of my front tyres has gone bald', ['SYM-TYRE-WEAR']],
  ['I have to fill air in the rear left every three days', ['SYM-TYRE-AIR']],
  ['Loud screech from the engine for a minute after starting on cold mornings', ['SYM-BELT-SQUEAL']],
  ['There is a droning sound that gets louder the faster I go', ['SYM-HUM-SPEED']],
  ['Tak tak tak sound when I take a U-turn', ['SYM-CLICK-TURN']],
  ['Engine revs up but the car does not move faster in fourth gear', ['SYM-CLUTCH-SLIP']],
  ['It is difficult to put it in first, I have to force the lever', ['SYM-CLUTCH-HARD', 'SYM-GEAR-GRIND']],
  ['Something smells like it is burning after a long drive', ['SYM-BURN-SMELL']],
  ['I can smell petrol inside the car', ['SYM-FUEL-SMELL']],
  ['Earlier I got 18 kmpl, now barely 12', ['SYM-MILEAGE']],
  ['Dark soot coming from the silencer when I accelerate', ['SYM-SMOKE-BLACK']],
  ['I keep topping up engine oil every month and there is bluish smoke', ['SYM-SMOKE-BLUE']],
  ['There are dark drops on my parking floor under the engine', ['SYM-OIL-LEAK']],
  ['The coolant bottle is empty again but the gauge is normal', ['SYM-COOLANT-LOSS']],
  ['The passenger side carpet is soaking wet', ['SYM-AC-WATER']],
  ['An engine-shaped yellow light is on but the car drives fine', ['SYM-CHECK-LIGHT']],
  ['Engine light came on yesterday. Car is running fine, I just want it checked.', ['SYM-CHECK-LIGHT']],
  ['It hesitates and bucks when I press the accelerator', ['SYM-HESITATE', 'SYM-ENGINE-SHAKE']],
  ['The rpm stays at 1500 even when I am not touching the pedal', ['SYM-HIGH-IDLE']],
  ['Self is not taking, only a tick sound when I turn the key', ['SYM-NO-CRANK', 'SYM-BATTERY']],
  ['My right side light does not work at night', ['SYM-HEADLIGHT']],
  ['The driver glass will not go up', ['SYM-WINDOW']],
  ['The key fob does not open the doors any more', ['SYM-CENTRAL-LOCK']],
  ['Nothing happens when I press the hooter', ['SYM-HORN']],
  ['In the rain the blades leave lines and I cannot see', ['SYM-WIPER']],
  ['I have to press the brake really hard to stop', ['SYM-BRAKE-HARD']],
  ['When I brake the car swerves to the left', ['SYM-BRAKE-PULL']],
  ['The car has suddenly become as noisy as a tractor', ['SYM-EXHAUST-LOUD']],
  ['A tinny buzzing from below the floor at certain speeds', ['SYM-RATTLE-UNDER']],
  ['Sewing machine type sound from the top of the engine', ['SYM-TICKING']],
  ['After filling fuel it cranks for a long time before starting', ['SYM-HOT-RESTART']],
  ['A red oil can symbol blinks when I idle', ['SYM-OIL-LIGHT']],
  ['The car rolls back on a slope even with the hand lever pulled', ['SYM-HANDBRAKE']],
];
let top1 = 0, top3 = 0;
const misses = [];
for (const [phrase, expected] of CASES) {
  const got = ((await runTool('lookup_symptoms', { description: phrase }, ['lookup_symptoms'])).matches ?? []).map(m => m.id);
  if (expected.includes(got[0])) top1++;
  if (got.some(id => expected.includes(id))) top3++; else misses.push(`  miss  "${phrase}"  wanted ${expected.join(' or ')}, got ${got.join(', ') || 'nothing'}`);
}
console.log(`Search mode: ${vectorSearchOn() ? 'meaning + keywords' : 'keywords only'}`);
console.log(`Right entry first:    ${top1} of ${CASES.length}`);
console.log(`Right entry in top 3: ${top3} of ${CASES.length}`);
console.log(misses.join('\n'));
