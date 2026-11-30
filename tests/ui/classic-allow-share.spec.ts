import { test, expect, type Page, type Locator } from '@playwright/test';
import { enableSemantics } from '../helpers/flutter';

// Smoke: a Beloved (TEST_USER, saved login) starts a Classic LifeWink and fills the form, but never saves it.
// Path: roles page -> "Create your LifeWinks" -> "Create Classic LifeWinks" -> "Create" tab -> "Custom Dated"
//       -> tick the QA Test recipient -> Continue -> type a date, a title and a message.
// Expected (from the tester, 3 Dec 2026): a Classic LifeWink must NOT show
// "Allow Recipient(s) to share this Classic LifeWink".
// It never clicks Preview, Save or Send, so it creates, changes, sends and pays for nothing.

test.use({ viewport: { width: 1440, height: 900 } });

/** Waits for the next screen. If a first-visit tutorial pop-up covers it, closes the pop-up with "Ok". */
async function passTutorial(page: Page, next: Locator) {
  const ok = page.getByRole('button', { name: 'Ok', exact: true });
  await expect(ok.or(next).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(1500); // the pop-up opens a moment after the screen
  if (await ok.isVisible()) await ok.click();
  await expect(next).toBeVisible();
}

/**
 * Evidence: draws a red box with a "DEFECT" label around the given parts of the page, saves a screenshot,
 * adds it to the report, then removes the box. It only draws on the screen; it does not change the app.
 */
async function saveMarkedScreenshot(page: Page, parts: Locator[], label: string, fileName: string) {
  const viewportHeight = page.viewportSize()?.height ?? 900;
  const boxes = async () => (await Promise.all(parts.map((p) => p.boundingBox()))).filter((b) => b !== null);
  let found = await boxes();
  if (found.length === 0) return;
  const bottom = Math.max(...found.map((b) => b.y + b.height));
  if (bottom > viewportHeight - 40) {
    // The part is below the screen: scroll the form so it can be seen in the picture.
    await page.mouse.move(720, 500);
    await page.mouse.wheel(0, bottom - viewportHeight + 200);
    await page.waitForTimeout(1000);
    found = await boxes();
  }
  const x = Math.min(...found.map((b) => b.x));
  const y = Math.min(...found.map((b) => b.y));
  const right = Math.max(...found.map((b) => b.x + b.width));
  const lower = Math.max(...found.map((b) => b.y + b.height));
  await page.evaluate(({ x, y, w, h, label }) => {
    const box = document.createElement('div');
    box.id = 'qa-defect-mark';
    Object.assign(box.style, {
      position: 'fixed', left: `${x - 10}px`, top: `${y - 10}px`, width: `${w + 20}px`, height: `${h + 20}px`,
      border: '4px solid red', borderRadius: '8px', zIndex: '2147483647', pointerEvents: 'none',
    });
    const tag = document.createElement('div');
    tag.textContent = label;
    Object.assign(tag.style, {
      position: 'absolute', left: '-4px', top: '-36px', background: 'red', color: 'white',
      font: 'bold 16px Arial, sans-serif', padding: '5px 10px', borderRadius: '4px', whiteSpace: 'nowrap',
    });
    box.appendChild(tag);
    document.body.appendChild(box);
  }, { x, y, w: right - x, h: lower - y, label });
  const path = test.info().outputPath(fileName);
  await page.screenshot({ path });
  await test.info().attach('defect screenshot (marked)', { path, contentType: 'image/png' });
  await page.evaluate(() => document.getElementById('qa-defect-mark')?.remove());
}

test('Classic LifeWink form does not show "Allow Recipient(s) to share"', async ({ page }) => {
  test.setTimeout(150_000);

  await page.goto('/');
  await page.waitForURL(/access-menu-route/, { timeout: 60_000 });
  await enableSemantics(page);

  // Roles page -> Classic -> Create tab
  const createYourLifeWinks = page.getByRole('button', { name: 'Create your LifeWinks' });
  await passTutorial(page, createYourLifeWinks);
  await createYourLifeWinks.click();

  const createClassic = page.getByRole('button', { name: 'Create Classic LifeWinks' });
  await passTutorial(page, createClassic);
  await createClassic.click();

  const createTab = page.getByRole('button', { name: 'Create', exact: true });
  await passTutorial(page, createTab);
  await createTab.click();

  // Occasion: Custom Dated
  const customDated = page.getByRole('button', { name: /^Custom Dated\b/ });
  await passTutorial(page, customDated);
  await customDated.click();

  // Recipient: the QA Test contact, then Continue
  const recipient = page.getByRole('button', { name: 'QATestDaniel Grace' });
  await passTutorial(page, recipient);
  await page.getByRole('checkbox').first().click();
  const continueButton = page.getByRole('button', { name: 'Continue', exact: true });
  await expect(continueButton).toBeVisible();
  await continueButton.click();

  // Form: date, title, message (typed only, never saved)
  const date = page.getByRole('textbox', { name: 'MM / DD' });
  await passTutorial(page, date);
  await date.click();
  // The date opens a "Select Month and Date" pop-up with two sliders. Keep its date and press the pop-up's own
  // Save: it only puts the date into the field; it does not save the LifeWink.
  const datePicker = page.getByRole('alertdialog').filter({ hasText: 'Select Month and Date' });
  await expect(datePicker).toBeVisible();
  await datePicker.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(datePicker).not.toBeVisible();
  // Flutter draws the chosen date (e.g. "12 / 03") itself, so the input value stays empty for Playwright.
  // The field loses its empty "MM / DD" label once it holds a date.
  await expect(page.getByRole('textbox', { name: 'MM / DD' })).toHaveCount(0);

  const title = page.getByRole('textbox', { name: 'Enter a title' });
  await title.fill('QA Test smoke title');
  await expect(title).toHaveValue('QA Test smoke title');

  const message = page.getByRole('textbox', { name: 'What would you like to share?' });
  // Flutter can take a moment to accept typing in this box (seen once on 3 Dec): click, type, and try again until it holds.
  await expect(async () => {
    await message.click();
    await message.fill('');
    await message.pressSequentially('QA Test smoke message', { delay: 20 });
    await expect(message).toHaveValue('QA Test smoke message', { timeout: 2_000 });
  }).toPass({ timeout: 20_000 });

  // The check: the share option must not be on a Classic LifeWink
  const shareOption = page.getByText('Allow Recipient(s) to share this Classic LifeWink');
  if (await shareOption.isVisible()) {
    // Evidence for the defect: a screenshot with the option and its switch marked in red.
    await saveMarkedScreenshot(page, [shareOption, page.getByRole('switch')],
      'DEFECT: "Allow share" should not show on a Classic LifeWink', 'defect-allow-share-marked.png');
  }
  await expect(shareOption).not.toBeVisible();
});
