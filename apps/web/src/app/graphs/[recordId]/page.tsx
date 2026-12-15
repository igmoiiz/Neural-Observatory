import { GraphPage } from "@/components/pages/GraphPage";

export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ recordId: string }>;
  searchParams: Promise<{ run?: string | string[] }>;
}) {
  const { recordId } = await params;
  const { run } = await searchParams;
  return <GraphPage recordId={recordId} runId={typeof run === "string" ? run : null} />;
}
