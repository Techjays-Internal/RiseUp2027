// Shared session rules for the login script, the global setup and the tests.

export const AUTH_FILE = '.auth/ap-user.json';
export const LOGIN_COMMAND = 'npm run login';
export const SESSION_EXPIRED = `Session expired: run ${LOGIN_COMMAND} again`;

const LOGIN_PATH = /(^|\/)(login|signin|sign-in|logout|oauth2?|saml)(\/|$)/i;

/**
 * True when the page is a login or Microsoft sign-in page:
 * the host is not the app host, or the path looks like a login path.
 * @param {string} url  the page URL now
 * @param {string} baseUrl  BASE_URL (read with process.env)
 * @returns {boolean}
 */
export function isLoginUrl(url, baseUrl) {
  let page;
  let app;
  try {
    page = new URL(url);
    app = new URL(baseUrl);
  } catch {
    return true;
  }
  if (page.host !== app.host) return true;
  return LOGIN_PATH.test(page.pathname);
}
