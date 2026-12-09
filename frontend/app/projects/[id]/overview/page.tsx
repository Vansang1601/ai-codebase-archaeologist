import { redirect } from "next/navigation";

export default async function ProjectOverviewRedirect({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  redirect(`/repos/${encodeURIComponent(id)}?tab=overview`);
}
