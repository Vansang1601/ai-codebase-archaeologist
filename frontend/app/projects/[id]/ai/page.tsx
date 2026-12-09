import { redirect } from "next/navigation";

export default async function ProjectAiRedirect({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  redirect(`/repos/${encodeURIComponent(id)}?tab=ai`);
}
