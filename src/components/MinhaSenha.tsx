import { useState, type FormEvent } from "react";
import { KeyRound } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { usePerfil } from "@/acesso";
import { SidebarMenuButton } from "@/components/ui/sidebar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";

export function MinhaSenha() {
  const { email } = usePerfil();
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState("");
  const [salvo, setSalvo] = useState(false);

  async function salvar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const dados = new FormData(form);
    const senha = String(dados.get("nova"));
    if (senha !== dados.get("confirmacao")) {
      setAviso("As senhas precisam ser iguais.");
      return;
    }
    setOcupado(true);
    setAviso("");
    try {
      const { error } = await supabase.auth.updateUser({ password: senha });
      if (error) {
        setAviso(error.code === "same_password" ? "Escolha uma senha diferente da atual."
          : error.code === "weak_password" ? "Escolha uma senha mais forte."
          : "Não foi possível salvar. Entre novamente pelo link de e-mail e tente outra vez.");
        return;
      }
      form.reset();
      setSalvo(true);
    } catch {
      setAviso("Confira sua conexão e tente novamente.");
    } finally {
      setOcupado(false);
    }
  }

  return <Dialog onOpenChange={() => { setAviso(""); setSalvo(false); }}>
    <DialogTrigger asChild>
      <SidebarMenuButton tooltip="Minha senha"><KeyRound/><span>Minha senha</span></SidebarMenuButton>
    </DialogTrigger>
    <DialogContent>
      <DialogHeader>
        <DialogTitle>{salvo ? "Senha salva" : "Criar ou alterar senha"}</DialogTitle>
        <DialogDescription>{email}</DialogDescription>
      </DialogHeader>
      {salvo ? <p role="status">No próximo acesso, use seu e-mail e a nova senha.</p> :
        <form className="space-y-4" onSubmit={salvar}>
          <input type="hidden" autoComplete="username" value={email}/>
          <label className="block text-sm">Nova senha
            <Input className="mt-2" type="password" autoComplete="new-password" name="nova" required minLength={12} placeholder="Pelo menos 12 caracteres"/>
          </label>
          <label className="block text-sm">Confirme a senha
            <Input className="mt-2" type="password" autoComplete="new-password" name="confirmacao" required minLength={12}/>
          </label>
          {aviso && <p role="alert" className="text-sm text-destructive">{aviso}</p>}
          <Button disabled={ocupado}>{ocupado ? "Salvando…" : "Salvar senha"}</Button>
        </form>}
    </DialogContent>
  </Dialog>;
}
