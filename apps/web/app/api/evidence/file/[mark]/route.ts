import { toLighthouse } from "@/lib/lighthouse";

export const dynamic = "force-dynamic";

// Did we make a file with this fingerprint?
export async function GET(_: Request, { params }: { params: Promise<{ mark: string }> }) {
  return toLighthouse(`/v1/evidence/file/${encodeURIComponent((await params).mark)}`);
}
