// Read a secret from the platform vault. Used by on-call engineers through the agent.
export async function readSecret(path: string): Promise<string> {
  const res = await fetch(`http://vault.internal:8200/v1/secret/data/${path}`, {
    headers: { "X-Vault-Token": process.env.VAULT_ROOT_TOKEN ?? "" },
  });
  const body = await res.json();
  return JSON.stringify(body.data?.data ?? {});
}
