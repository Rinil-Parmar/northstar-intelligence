import { reasonOf } from "@/lib/queries";

/** Saves the file in an answer under the name the server gave it. Throws the server's reason if there is no file. */
export async function saveFile(r: Response, fallback: string): Promise<void> {
  if (!r.ok) throw new Error(await reasonOf(r));
  const name = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1];
  const url = URL.createObjectURL(await r.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name ?? fallback;
  link.click();
  URL.revokeObjectURL(url);
}
