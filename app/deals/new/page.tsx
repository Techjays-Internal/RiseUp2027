import { auth } from "@/auth";
import { redirect } from "next/navigation";
import NewDealForm from "./NewDealForm";

export const dynamic = "force-dynamic";

export default async function NewDeal() {
  const session = await auth();
  if (!session?.user?.email) redirect("/");
  return (
    <>
      <h1>New deal</h1>
      <p className="muted">Upload the sales side and the delivery side of one deal.</p>
      <NewDealForm />
    </>
  );
}
