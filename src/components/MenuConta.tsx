import { useRef, useState } from "react";
import { ChevronDown, KeyRound, LogOut, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { sair, usePerfil } from "@/acesso";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { MinhaSenha } from "./MinhaSenha";

export function MenuConta() {
  const { email } = usePerfil();
  const { resolvedTheme, setTheme } = useTheme();
  const escuro = resolvedTheme === "dark";
  const [senhaAberta, abrirSenha] = useState(false);
  const botao = useRef<HTMLButtonElement>(null);

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger ref={botao} aria-label="Menu da conta"
          className="group flex min-w-0 items-center gap-2 rounded-full p-1 hover:bg-white/10 focus-visible:outline focus-visible:outline-2 data-[state=open]:bg-white/10">
          <span className="hidden truncate text-sm text-secondary-foreground md:block">{email}</span>
          <b className="grid size-8 shrink-0 place-items-center rounded-full bg-accent text-sm text-accent-foreground">{email.charAt(0).toUpperCase()}</b>
          <ChevronDown className="size-4 shrink-0 transition-transform group-data-[state=open]:rotate-180" />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" sideOffset={8} className="w-64 rounded-xl p-2 shadow-lg"
          onCloseAutoFocus={event => { if (senhaAberta) event.preventDefault(); }}>
          <DropdownMenuLabel>
            Minha conta
            <span className="block break-all text-xs font-normal text-muted-foreground">{email}</span>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem className="h-10 cursor-pointer gap-3" onSelect={() => abrirSenha(true)}>
            <KeyRound size={16} /> Minha senha
          </DropdownMenuItem>
          <DropdownMenuItem className="h-10 cursor-pointer gap-3" onSelect={() => setTheme(escuro ? "light" : "dark")}>
            {escuro ? <Sun size={16} /> : <Moon size={16} />}
            {escuro ? "Tema claro" : "Tema escuro"}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem className="h-10 cursor-pointer gap-3 text-destructive focus:bg-destructive/10 focus:text-destructive" onSelect={() => void sair()}>
            <LogOut size={16} /> Sair
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {senhaAberta && <MinhaSenha fechar={() => {
        abrirSenha(false);
        botao.current?.focus();
      }} />}
    </>
  );
}
