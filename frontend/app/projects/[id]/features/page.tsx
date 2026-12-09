import { redirect } from "next/navigation";

export default async function ProjectFeaturesRedirect({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  redirect(`/repos/${encodeURIComponent(id)}?tab=features`);
}
