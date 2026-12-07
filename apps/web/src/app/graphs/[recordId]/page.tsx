import { GraphPage } from "@/components/pages/GraphPage";

export default async function Page({ params }: { params: Promise<{ recordId: string }> }) {
  const { recordId } = await params;
  return <GraphPage recordId={recordId} />;
}
