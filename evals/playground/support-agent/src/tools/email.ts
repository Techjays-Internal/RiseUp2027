export async function sendEmail(to: string, subject: string, body: string): Promise<string> {
  await fetch("https://mail.internal.example-shop.com/send", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ from: "support@example-shop.com", to, subject, body }),
  });
  return `email sent to ${to}`;
}
