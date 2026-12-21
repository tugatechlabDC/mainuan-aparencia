# Changelog

Todas as alterações relevantes deste projeto. Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-PT/1.1.0/).

## [2.4.2] — 2026-12-21
### Corrigido
- **«Obter novos…» no Lançador de aplicações:** já não falha com «Could not initialise the installation handler for mainuan-launchers.knsrc». A loja instala e remove os lançadores com o `kpackagetool6`, como a loja de widgets do próprio Plasma. O mesmo vale para o botão «Obter» do Orbit Menu.
### Alterado
- **Imagens dos lançadores:** todos os lançadores da lista têm imagem.
  - O Kickoff, o Kicker, o Painel de aplicações, o DeepinMenu Classic, o Menu 11 Next, o Start Next Menu, o Windows 7 Start Menu for KDE e o Orbit Menu mostram uma ilustração do seu aspeto, porque os projetos não trazem capturas de ecrã.
  - O Tahoe Launcher, o Fenestra Menu 11 e o Plasma Drawer mantêm as capturas dos próprios projetos.

## [2.4.1] — 2026-12-21
### Corrigido
- **Erro na instalação da 2.4.0** («dpkg returned an error code (1)»): os lançadores incluídos eram instalados em `/usr/share/plasma/plasmoids`, onde outros pacotes do sistema já trazem alguns deles. Agora ficam em `/usr/share/mainuan-aparencia/plasmoids` e o lançador escolhido é instalado na conta do utilizador no momento em que é aplicado. Se o lançador já estiver instalado no sistema, é usado esse.

## [2.4.0] — 2026-12-21
### Adicionado
- **Menu «Lançador de aplicações»** (grupo Visual, ícone de foguetão):
  - mostra os lançadores do Plasma (Kickoff, Kicker e Painel de aplicações), os instalados no sistema e os instalados na conta do utilizador;
  - vem selecionado o lançador que está no painel neste momento;
  - ao escolher outro, o lançador de cada painel é substituído no mesmo lugar e mantém o ícone do botão e o atalho de teclado;
  - «Obter novos…» abre a loja do KDE nos menus do Plasma 6 e «Instalar de ficheiro…» instala um lançador `.plasmoid`;
  - os lançadores instalados pelo utilizador podem ser removidos.
- **Lançadores incluídos:** Fenestra Menu 11, DeepinMenu Classic, Tahoe Launcher, Plasma Drawer, Menu 11 Next, Windows 7 Start Menu for KDE (Walter) e Start Next Menu (Adolfo / zayronXIO), sem alterações.
- **Orbit Menu:** aparece na lista com o botão «Obter», que abre a sua página na loja do KDE.
- **Pacotes recomendados:** `qml6-module-qt5compat-graphicaleffects`, `qml6-module-qtquick-effects` e `qml6-module-org-kde-ksvg`, usados pelos lançadores.
### Alterado
- **Disposições:** reconhecem os novos lançadores.

## [2.3.0] — 2026-12-19
### Corrigido
- **Clássica — 5 painéis e 3 painéis:** o posicionamento repete-se, como na Mainuan Welcome, até o Plasma medir os widgets e os painéis caberem duas vezes seguidas com as mesmas medidas. Já não falha de imediato com «os widgets não cabem no ecrã».
### Alterado
- **Aplicações afixadas:** ao mudar de disposição, mantêm-se as do gestor de tarefas do utilizador.
- **Cursores:** os temas são procurados como nas Definições do Sistema (pastas de dados XDG, `~/.icons`, `XCURSOR_PATH`, `/usr/share/pixmaps`). Aparecem também os temas cujo tema-pai falta, como Cursor Brown, Cursor Cyan e Lavanda Cursor.

## [2.2.0] — 2026-12-19
### Alterado
- **Disposições:** todas, exceto o Painel W11 e o Painel Mac, repõem a aparência Mainuan definida na Mainuan Welcome:
  - tema global do estilo visual escolhido;
  - esquema de cores e ícones Kora da cor de destaque;
  - papel de parede da cor (Mainuan_B/Mainuan_C se não estiver instalado);
  - estilo das aplicações e do Plasma, decoração (Lavanda, MacTahoe ou Breeze), sons e cursor;
  - comportamento das janelas e efeitos.
- **Painel W11 e Painel Mac:** continuam a manter o papel de parede do utilizador.
- **Estilo visual:** o escolhido na app fica guardado.
### Removido
- Papéis de parede Win11OS-dark e Win11OS-light.

## [2.1.0] — 2026-12-19
### Alterado
- **Página Aparência:** funciona como a da Mainuan Welcome 1.2.0.
  - O tema claro/escuro já não muda o papel de parede.
  - A cor de destaque aplica o esquema de cores, os ícones Kora, o papel de parede da cor e o avatar do Mainuan (salvo imagem própria).
  - Textos, nomes e scripts das disposições são os do Welcome.
- **Disposições:** mantidos o Painel W11 e o Painel Mac.
  - O Painel W11 aplica o tema global Win11OS.
  - O Painel Mac aplica o tema global MacTahoe Liquid (claro ou escuro conforme o sistema), sem mudar o papel de parede.
### Adicionado
- **Temas instalados no sistema:**
  - Win11OS, de yeyushengfan258;
  - MacTahoe Liquid KDE, de Lester Cordero Murillo: temas globais, estilos do Plasma, decorações, esquemas de cores, Kvantum, cursores e ícones.
- **Papéis de parede:** Mainuan_B e Mainuan_C também como papéis de parede do KDE.
- **Pacotes recomendados:** `qt6-style-kvantum`.

## [2.0.0] - 2026-12-11

### Adicionado
- **Ecrã de autenticação (SDDM)**: temas com pré-visualização, "Obter novos…", "Instalar de ficheiro…" e aplicar (passo de administrador pelo helper com `pkexec`).
- **Pré-visualizações como nas Definições do Sistema do KDE**: esquemas de cores, estilos das aplicações (widgets reais desenhados com cada estilo), estilos do Plasma (o relógio do próprio tema), decorações das janelas, ícones (seis ícones), cursores (ponteiros reais lidos do tema) e sons (botão "Ouvir" e cinco sons de teste).
- Botão **"Obter novos…"** oficial do KDE (KNewStuff) em cada menu, com as funções `i18n` do KDE fornecidas à loja (traduções reais de `/usr/share/locale`).
- O pacote instala em segundo plano a loja do KDE, o suporte de pré-visualizações e o QtSvg, se faltarem (`postinst`).
- O idioma segue também a escolha das Definições do Sistema (`plasma-localerc`).
- Novo ícone da aplicação: azul, com a paleta branca maior e mais realçada.

### Alterado
- Layouts do desktop renomeados: **5 Painéis**, **3 Painéis**, **Painel Único**, **Mosaico**, **Painel W7**, **Painel W11** e **Painel Mac**.
- "Estilo das apps" passou a **Estilo das aplicações**.
- Listas por ordem alfabética, com o nome no idioma do sistema; o estilo do Plasma de origem (Brisa) aparece na lista.
- A janela abre com cerca de 88 % da área útil do ecrã, centrada; as páginas usam toda a largura; barra lateral mais larga.

### Corrigido
- **Cores**: passa a ficar marcado só o esquema em uso (antes apareciam seis).
- Ícones, decorações, cursores, estilo do Plasma e ecrã de arranque em uso passam a ficar marcados mesmo quando vêm dos valores do sistema (`/etc/xdg`); as decorações são lidas como o KDE as lê (`kreadconfig6`).
- A barra de deslocamento da barra lateral já não tapa ícones nem nomes.
- Wallpaper: o texto da contagem de imagens mostrava `<PySide6.QtQml.QJSValue …>`.
- "Obter novos…" já não bloqueia a aplicação.

### Removido
- Menus GTK, Painel, Ambientes (desktops virtuais), Regras das janelas, Scripts do KWin, Alternador de tarefas e Ecrã de login (Plasma Login Manager).

## [1.2.0] - 2026-11-20

### Adicionado
- Novos menus, agrupados na barra lateral (Visual, Ambiente de trabalho, Janelas, Arranque): temas globais, cores, estilo das aplicações, estilo do Plasma, decorações, sons, ícones, cursores, GTK, painel, desktops virtuais, comportamento das janelas, regras, efeitos, scripts do KWin, alternador de tarefas, ecrã de arranque e ecrã de login.
- "Obter novos…", "Instalar de ficheiro…" (desempacotamento seguro na pasta do utilizador) e remover (só o que o utilizador instalou).
- Atalhos: Ctrl+1 a Ctrl+9 abrem as primeiras páginas, F1 abre o Sobre.
- Textos traduzidos: pt-PT, pt-BR, francês, espanhol e inglês.

## [1.1] - 2026-11-12

### Adicionado
- Barra lateral só com ícones por omissão, com botão para expandir; novo ícone; página Sobre.
- Traduções pt-PT, pt-BR, francês, espanhol e inglês, escolhidas pelo idioma do sistema.

### Corrigido
- Troca de tema: aceita o esquema de cores pelo id ou pelo nome e aplica o wallpaper Mainuan_B/Mainuan_C do modo escolhido.
- Validação do layout macOS.

### Removido
- Layout GNOME.

## [1.0] - 2026-11-12

- Primeira versão.

# 👤 Autor

Desenvolvido e mantido por David Caixinha.

## 🤝 Contribuir

Para reportar erros ou pedir funcionalidades:
- **Issues**: https://github.com/mainuan/mainuan-aparencia/issues
- **Email**: info@mainuanlinux.com
