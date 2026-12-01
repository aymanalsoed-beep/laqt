// لوحة «لقط»: قراءة الفوائد المقترحة وقبولها أو ردها.
// لا مفتاح خاص بها: تتحقق من مفتاح GitHub الذي دخل به صاحب الموقع إلى اللوحة،
// فتقبل من له صلاحية الكتابة في المستودع وحده. والمفتاح لا يُحفظ هنا.
import { createClient } from "npm:@supabase/supabase-js@2";

const REPO = Deno.env.get("LAQT_REPO") ?? "aymanalsoed-beep/laqt";
const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-github-token",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

async function canWrite(token: string): Promise<boolean> {
  const r = await fetch(`https://api.github.com/repos/${REPO}`, {
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "User-Agent": "laqt-admin" },
  });
  if (!r.ok) return false;
  const repo = await r.json();
  return repo?.permissions?.push === true;
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return json({ error: "method" }, 405);
  const token = req.headers.get("x-github-token") ?? "";
  if (!token || !(await canWrite(token))) return json({ error: "forbidden" }, 403);

  const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const p = await req.json().catch(() => ({}));

  if (p.action === "list") {
    const status = ["new", "accepted", "rejected"].includes(p.status) ? p.status : "new";
    const { data, error } = await db.from("laqt_suggestions").select("*")
      .eq("status", status).order("id", { ascending: status === "new" }).limit(200);
    return error ? json({ error: error.message }, 500) : json({ items: data });
  }
  if (p.action === "decide") {
    if (!Number.isInteger(p.id) || !["accepted", "rejected", "new"].includes(p.status)) return json({ error: "bad" }, 400);
    const { error } = await db.from("laqt_suggestions").update({
      status: p.status,
      entry_id: p.status === "accepted" && Number.isInteger(p.entry_id) ? p.entry_id : null,
      decided_at: p.status === "new" ? null : new Date().toISOString(),
    }).eq("id", p.id);
    return error ? json({ error: error.message }, 500) : json({ ok: true });
  }
  return json({ error: "action" }, 400);
});
