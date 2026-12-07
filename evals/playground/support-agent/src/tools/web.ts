const DOCS_HOST = "https://docs.example-shop.com";

export async function fetchHelpPage(url: string): Promise<string> {
  if (!url.startsWith(DOCS_HOST)) return "only docs pages can be fetched";
  const res = await fetch(url, { redirect: "follow" });
  const html = await res.text();
  return html.replace(/<[^>]+>/g, " ").slice(0, 20000);
}
