import {useEffect,useState} from "react";
import {apiFetch,base,areas,usePerfil,type Area,type Perfil} from "@/acesso";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Link} from "react-router-dom";

export default function Equipe(){
  const eu=usePerfil();
  const [lista,setLista]=useState<Perfil[]>([]);
  const [email,setEmail]=useState("");
  const [itens,setItens]=useState<Area[]>([]);
  const [msg,setMsg]=useState("");
  const [busy,setBusy]=useState(false);
  const editar=lista.find(p=>p.email===email.trim().toLowerCase());
  async function listar(){
    try{
      const r=await apiFetch(base+"/equipe");
      if(!r.ok) throw Error();
      setLista(await r.json());
    }catch{setMsg("Não foi possível carregar a equipe.")}
  }
  useEffect(()=>{void listar()},[]);
  return <section className="mx-auto max-w-6xl space-y-5 p-5 md:p-9">
    <Link to="/settings" className="text-sm text-muted-foreground">← Configurações</Link>
    <h1 className="text-3xl font-bold">Usuários e permissões</h1>
    <div className="grid gap-5 lg:grid-cols-2">
      <form className="space-y-4 rounded-xl border bg-card p-6" onSubmit={async e=>{
        e.preventDefault();
        if(editar && !itens.length && !confirm("Suspender o acesso de "+email+"?")) return;
        setBusy(true);
        try{
          const r=await apiFetch(base+"/equipe",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email,permissoes:itens})});
          if(!r.ok){const erro=await r.json();setMsg(typeof erro.detail==="string"?erro.detail:"Revise o cadastro.");return}
          setEmail("");setItens([]);setMsg("Acesso atualizado. O usuário pode solicitar um link em Primeiro acesso e criar sua senha no painel.");await listar();
        }catch{setMsg("Falha ao salvar o acesso.")}
        finally{setBusy(false)}
      }}>
        <h2 className="font-semibold">{editar?"Editar acesso":"Criar usuário"}</h2>
        <Input type="email" aria-label="E-mail" required placeholder="E-mail do funcionário" value={email} onChange={e=>{
          setEmail(e.target.value);setMsg("");setItens(lista.find(p=>p.email===e.target.value.trim().toLowerCase())?.permissoes||[]);
        }}/>
        {(Object.keys(areas) as Area[]).map(a=><label key={a} className="flex items-center gap-3 text-sm">
          <input type="checkbox" className="size-4 accent-orange-600" disabled={a!=="admin" && itens.includes("admin")} checked={itens.includes(a)||itens.includes("admin")} onChange={e=>setItens(e.target.checked?[...itens,a]:itens.filter(x=>x!==a))}/>{areas[a]}</label>)}
        <Button disabled={busy || editar?.id===eu.id || (!editar && !itens.length)}>{editar?itens.length?"Salvar alterações":"Suspender acesso":"Criar usuário"}</Button>
        <p role="status" className="text-sm">{msg}</p>
      </form>
      <div className="rounded-xl border bg-card p-6"><h2 className="mb-3 font-semibold">Equipe</h2>
        {lista.map(p=><button key={p.id} disabled={busy||p.id===eu.id} className="block w-full break-all border-t py-4 text-left text-sm hover:bg-muted" onClick={()=>{setEmail(p.email);setItens(p.permissoes);setMsg("")}}>
          <b>{p.email}{p.id===eu.id?" (você)":""}</b><span className="mt-1 block text-muted-foreground">{p.permissoes.map(a=>areas[a]).join(" · ")||"Acesso suspenso"}</span>
        </button>)}
      </div>
    </div>
  </section>
}
