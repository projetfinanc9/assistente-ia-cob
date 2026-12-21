import {useEffect,useState,type ReactNode} from "react";
import {Mail,ArrowRight} from "lucide-react";
import {supabase} from "@/integrations/supabase/client";
import {Contexto,base,apiFetch,sair,type Perfil} from "./acesso";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";

export default function Entrada({children}:{children:ReactNode}){
  const [perfil,setPerfil]=useState<Perfil>();
  const [link,setLink]=useState(false);
  const [email,setEmail]=useState("");
  const [logado,setLogado]=useState(false);
  const [aviso,setAviso]=useState("");
  const [busy,setBusy]=useState(true);
  useEffect(()=>{
    let id="";
    async function carregar(){
      try{
        const {data:{session}}=await supabase.auth.getSession();
        if(!session) return;
        id=session.user.id;
        setLogado(true);
        const res=await apiFetch(base+"/equipe/eu");
        if(!res.ok) throw Error(res.status===403?"Acesso não liberado. Fale com o administrador.":"Não foi possível verificar seu acesso.");
        const dados=await res.json();
        if(dados.id===id) setPerfil(dados);
      }catch(e){setAviso(e instanceof Error?e.message:"Confira a conexão.")}
      finally{setBusy(false)}
    }
    void carregar();
    const {data}=supabase.auth.onAuthStateChange((event,session)=>{
      if(event==="SIGNED_OUT" || (event==="SIGNED_IN" && session && id && id!==session.user.id)) location.replace(location.pathname);
    });
    return ()=>data.subscription.unsubscribe();
  },[]);
  if(perfil) return <Contexto.Provider value={perfil}>{children}</Contexto.Provider>;
  return <main className="grid min-h-screen place-items-center bg-slate-950 p-5">
    <form className="w-full max-w-md space-y-5 rounded-2xl border-t-4 border-orange-500 bg-card p-8 shadow-xl" onSubmit={async e=>{
      e.preventDefault();
      const dados = new FormData(e.currentTarget);
      setBusy(true);
      setAviso("");
      try{
        if (!link) {
          const {error} = await supabase.auth.signInWithPassword({
            email: email.trim().toLowerCase(), password: String(dados.get("senha"))
          });
          if(error) setAviso("Confira seu e-mail e senha ou solicite um link de acesso.");
          else location.reload();
          return;
        }
        const {error}=await supabase.auth.signInWithOtp({email:email.trim().toLowerCase(),options:{shouldCreateUser:false,emailRedirectTo:location.origin+location.pathname}});
        setAviso(error?"Confira seu cadastro ou aguarde antes de tentar novamente.":"Abra o link recebido por e-mail neste navegador para entrar.");
      }catch{setAviso("Não foi possível conectar. Tente novamente.")}
      finally{setBusy(false)}
    }}>
      <div className="text-xs font-bold tracking-[.22em] text-orange-600">LACA / FINANCEIRO</div>
      <h1 className="text-3xl font-bold">{logado?"Acesso da equipe":"Entrar no painel"}</h1>
      {!logado && <><label className="block text-sm font-medium"><Mail className="mr-2 inline size-4"/>E-mail cadastrado
        <Input className="mt-2" type="email" autoComplete="username" placeholder="voce@empresa.com.br" required value={email} onChange={e=>setEmail(e.target.value)}/></label>
        {!link && <label className="block text-sm font-medium">Senha
          <Input className="mt-2" name="senha" type="password" autoComplete="current-password" required/>
        </label>}
        <Button className="w-full" disabled={busy}>{busy?"Aguarde…":link?"Receber link de acesso":"Entrar"}<ArrowRight className="ml-2 size-4"/></Button>
        <Button type="button" variant="link" className="w-full" disabled={busy} onClick={()=>{setLink(!link);setAviso("")}}>
          {link?"Voltar para e-mail e senha":"Primeiro acesso ou esqueci a senha"}
        </Button></>}
      <p role="status" className="text-sm text-muted-foreground">{aviso || (logado?"Verificando permissões…":link?"Entre pelo link recebido neste navegador. Depois, abra Minha senha no menu lateral.":"Use o e-mail cadastrado pela sua equipe.")}</p>
      {logado && !busy && <Button type="button" onClick={sair}>Trocar de conta</Button>}
    </form>
  </main>
}
