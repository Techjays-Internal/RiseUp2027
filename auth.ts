import NextAuth from "next-auth";
import Google from "next-auth/providers/google";

// Sign-in is limited to one email domain. Set ALLOWED_EMAIL_DOMAIN to change it.
const allowedDomain = (process.env.ALLOWED_EMAIL_DOMAIN ?? "techjays.com").toLowerCase();

export const { handlers, auth, signIn, signOut } = NextAuth({
  trustHost: true,
  providers: [
    Google({
      clientId: process.env.GOOGLE_CLIENT_ID,
      clientSecret: process.env.GOOGLE_CLIENT_SECRET,
    }),
  ],
  callbacks: {
    async signIn({ profile }) {
      const email = String(profile?.email ?? "").toLowerCase();
      const verified = profile?.email_verified === true;
      return verified && email.endsWith("@" + allowedDomain);
    },
  },
});

// Use in every page and server action that reads or writes deal data.
export async function requireUser() {
  const session = await auth();
  if (!session?.user?.email) throw new Error("Not signed in");
  return session.user.email;
}
