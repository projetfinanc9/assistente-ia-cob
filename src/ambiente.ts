// Apenas dados públicos. O domínio oficial usa o mesmo projeto do Render.
export const producao = location.hostname === "chorle-financeiro.vercel.app";
export const apiFinanceiro = producao
  ? "https://assistente-ia-cob.onrender.com"
  : (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/,"");
export const supabaseUrl = producao
  ? "https://rbbftbnplkqbdijuqjid.supabase.co"
  : import.meta.env.VITE_SUPABASE_URL;
export const chavePublicavel = producao
  ? "sb_publishable_si5racF4uYQvUpQG1eB6Bw_C085Jaoq"
  : import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
