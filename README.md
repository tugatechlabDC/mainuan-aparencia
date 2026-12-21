<div align="center">

![Mainuan Aparência](usr/share/mainuan-aparencia/logoMainuan.png)

# MAINUAN APARÊNCIA

![Versão](https://img.shields.io/badge/versão-2.4.2-0fb5c4)
![Licença](https://img.shields.io/badge/licença-GPL--3.0--or--later-blue)
![Plataforma](https://img.shields.io/badge/plataforma-Linux%20%7C%20KDE%20Plasma-lightgrey)
![Interface](https://img.shields.io/badge/interface-Qt6%20%2F%20QML-41cd52)

Aplicação para personalizar o **KDE Plasma** num só sítio: tema claro/escuro com o wallpaper Mainuan correspondente, cor de destaque, estilo visual, layouts do desktop e menus de aparência com pré-visualizações como nas Definições do Sistema.

</div>

- Interface em Qt Quick / Kirigami, lógica em Python (PySide6).
- Idiomas: português (PT e BR), inglês, francês e espanhol, escolhidos automaticamente pelo idioma do sistema.
- Licença: GPL-3.0 ou posterior.

## 📸 Screenshots

<div align="center">
  <img src="assets/screenshots/screenshot1.png" width="32%" alt="Aparência"/>
  <img src="assets/screenshots/screenshot2.png" width="32%" alt="Aparência menu extendido"/>
</div>

## Funções

### Aparência (como na Mainuan Welcome)
- **Estilo visual:** Desfocado (Dream), Vidro (MacTahoe) ou Sólido (Breeze), cada um com a sua decoração de janelas.
- **Tema do sistema:** cores claras ou escuras em todo o sistema.
- **Cor de destaque:** esquema de cores do KDE, ícones Kora, papel de parede da cor e avatar do Mainuan (se o utilizador não tiver uma imagem sua).
- **Disposição dos painéis:**
  - Clássica — 5 painéis, 3 painéis, Painel único, Painel superior, Painel W7, Lomiri e Mosaico: repõem a aparência Mainuan (tema, cores, papel de parede, estilos, decorações, sons, ícones, cursores, comportamento e efeitos).
  - **Painel W11:** aplica o tema global Win11OS, sem mudar o papel de parede.
  - **Painel Mac:** aplica o tema global MacTahoe Liquid, sem mudar o papel de parede.
  - Antes de cada alteração é guardada uma cópia da disposição atual (botão «Repor a disposição anterior»). As aplicações afixadas no gestor de tarefas mantêm-se.

### Lançador de aplicações
Escolhe o menu que abre as aplicações a partir do painel. Mostra os lançadores do Plasma, os do sistema e os da conta do utilizador, com o atual selecionado. O escolhido substitui o atual no mesmo lugar e mantém o ícone e o atalho. Tem «Obter novos…» (loja do KDE) e «Instalar de ficheiro…». Inclui Fenestra Menu 11, DeepinMenu Classic, Tahoe Launcher, Plasma Drawer, Menu 11 Next, Windows 7 Start Menu for KDE e Start Next Menu; o Orbit Menu obtém-se da loja.

### Outros menus
Papel de parede, temas globais, cores, estilo das aplicações, estilo do Plasma, decorações das janelas, sons, ícones, cursores, comportamento das janelas, efeitos do ambiente de trabalho, ecrã inicial e ecrã de autenticação (SDDM), com pré-visualizações como nas Definições do Sistema, «Obter novos…» (loja do KDE) e «Instalar de ficheiro…».

## 📋 Requisitos

- Linux com **KDE Plasma** (Plasma 6 / Qt 6)
- Python 3
- PySide6 (módulos QtCore, QtGui, QtQml e QtQuick) e os módulos QML do Qt 6 e do Kirigami
- Recomendados: `plasma-workspace` e `libkf6kcmutils-bin`

As dependências são instaladas automaticamente pelo `apt` ao instalar o `.deb`.

## Instalação

Descarregue o ficheiro `.deb` da [última release](../../releases/latest) e instale-o:

```sh
sudo apt install ./mainuan-aparencia_2.4.2_all.deb
```
Também pode abrir o ficheiro com o Mainuan Store. Em segundo plano, o pacote instala os extras recomendados (loja do KDE, pré-visualizações e Kvantum).

Dependências obrigatórias: Python 3, PySide6 (QtCore, QtGui, QtQml, QtQuick), QML Kirigami e Qt Quick Controls.

Recomendadas (instaladas em segundo plano se faltarem): `knewstuff-dialog`, `qml6-module-org-kde-newstuff` (botão "Obter novos…"), `python3-pyside6.qtwidgets` e `python3-pyside6.qtsvg` (pré-visualizações), `sddm` e `kde-config-sddm`, `pkexec`.

Execução: procurar **Mainuan Aparência** no menu, ou `mainuan-aparencia` no terminal.

## Compilar o pacote

```
./build-deb.sh
```
Gera `build/mainuan-aparencia_<versão>.deb` (precisa de `dpkg-deb`).

## Estrutura do repositório

```
package/                      árvore do pacote (DEBIAN/ + usr/)
  DEBIAN/control, postinst, postrm
  usr/bin/mainuan-aparencia
  usr/lib/mainuan-aparencia/helper.py          passos de administrador (pkexec)
  usr/share/mainuan-aparencia/python/          código Python (PySide6)
  usr/share/mainuan-aparencia/qml/             interface QML (Kirigami)
  usr/share/mainuan-aparencia/layouts/         scripts de disposição do Plasma
  usr/share/mainuan-aparencia/wallpapers/      Mainuan_B.png, Mainuan_C.png
  usr/share/mainuan-aparencia/launchers/       pré-visualizações dos lançadores incluídos
  usr/share/{aurorae,color-schemes,Kvantum,plasma,icons}/   temas Win11OS e MacTahoe Liquid
  usr/share/mainuan-aparencia/plasmoids/       lançadores incluídos (instalados na conta ao escolher)
  usr/share/knsrcfiles/mainuan-launchers.knsrc loja do KDE: menus do Plasma 6
tools/stage_themes.py         atualiza os temas incluídos a partir dos projetos de origem
tools/stage_launchers.py      atualiza os lançadores incluídos a partir dos repositórios de origem
tools/draw_launcher_previews.py  desenha as ilustrações dos lançadores sem captura de ecrã
build.sh                      cria o .deb
```

## 🙏 Créditos

- Baseado no **Mainuan Welcome 1.0** (ruscher), cujas páginas QML e layouts deram origem a esta versão independente.
- Ícones de linha no estilo [Lucide](https://lucide.dev) (licença ISC).

## Segurança

O `helper.py` corre com `pkexec` e só aceita uma lista fechada de ações (imagem do ecrã de login, tema do SDDM, instalação de temas do SDDM e de alguns pacotes). Os ficheiros de temas são desempacotados com verificação (sem ligações simbólicas nem caminhos fora da pasta de destino).

## 📄 Licença

Distribuído sob a licença **GPL-3.0 ou posterior**. Vê o ficheiro [LICENSE](LICENSE).

## 👤 Autor

**David Caixinha** — tugatechlaDC

## 🤝 Contribuição

Para reportar erros ou pedir funcionalidades, abre um [Issue](https://github.com/mainuan/mainuan-aparencia/issues). Para propor alterações, envia um pull request para o ramo `main` e regista qualquer alteração visível no [CHANGELOG.md](CHANGELOG.md).

## Notas

- O Plasma Login Manager não existe nos repositórios de muitos sistemas baseados em Debian e substitui o SDDM, por isso a aplicação gere apenas o SDDM.
- Consulta o [CHANGELOG.md](CHANGELOG.md) e as [notas da versão](RELEASE_NOTES.md).
