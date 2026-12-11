<div align="center">

![Mainuan Aparência](usr/share/mainuan-aparencia/logoMainuan.png)

# MAINUAN APARÊNCIA

![Versão](https://img.shields.io/badge/versão-2.0.0-0fb5c4)
![Licença](https://img.shields.io/badge/licença-GPL--3.0--or--later-blue)
![Plataforma](https://img.shields.io/badge/plataforma-Linux%20%7C%20KDE%20Plasma-lightgrey)
![Interface](https://img.shields.io/badge/interface-Qt6%20%2F%20QML-41cd52)

Aplicação para personalizar o **KDE Plasma** num só sítio: tema claro/escuro com o wallpaper Mainuan correspondente, cor de destaque, estilo visual, layouts do desktop e menus de aparência com pré-visualizações como nas Definições do Sistema.

- Interface em Qt Quick / Kirigami, lógica em Python (PySide6).
- Idiomas: português (PT e BR), inglês, francês e espanhol, escolhidos automaticamente pelo idioma do sistema.
- Licença: GPL-3.0 ou posterior.

</div>

## 📸 Screenshots

<div align="center">
  <img src="assets/screenshots/screenshot1.png" width="32%" alt="Aparência"/>
  <img src="assets/screenshots/screenshot2.png" width="32%" alt="Aparência menu extendido"/>
</div>

## Funcionalidades

**Aparência**
- Estilo visual: desfocado, vítreo ou sólido.
- Tema do sistema: claro ou escuro (o wallpaper Mainuan muda junto).
- Cor de destaque (esquema KDE e ícones Kora).
- Layout do desktop (as alterações guardam uma cópia do layout atual): 5 Painéis, 3 Painéis, Painel Único, Painel superior, Painel W7, Lomiri, Mosaico, Painel Mac e Painel W11.

**Visual**: Temas globais, Cores, Estilo das aplicações, Estilo do Plasma, Decorações das janelas, Sons, Ícones e Cursores. Cada menu tem **Obter novos…** (loja do KDE), **Instalar de ficheiro…** e remover (só o que o utilizador instalou).

**Ambiente de trabalho**: Wallpaper.

**Janelas**: Comportamento e Efeitos.

**Arranque**: Ecrã de arranque e Ecrã de autenticação (SDDM).

**Atalhos**: `Ctrl+1` a `Ctrl+9` abrem as primeiras páginas; `F1` abre o Sobre.

## 📋 Requisitos

- Linux com **KDE Plasma** (Plasma 6 / Qt 6)
- Python 3
- PySide6 (módulos QtCore, QtGui, QtQml e QtQuick) e os módulos QML do Qt 6 e do Kirigami
- Recomendados: `plasma-workspace` e `libkf6kcmutils-bin`

As dependências são instaladas automaticamente pelo `apt` ao instalar o `.deb`.

## Instalação

Requer KDE Plasma 6 num sistema baseado em Debian.

```
sudo apt install ./mainuan-aparencia_2_0_0.deb
```

Dependências obrigatórias: Python 3, PySide6 (QtCore, QtGui, QtQml, QtQuick), QML Kirigami e Qt Quick Controls.

Recomendadas (instaladas em segundo plano se faltarem): `knewstuff-dialog`, `qml6-module-org-kde-newstuff` (botão "Obter novos…"), `python3-pyside6.qtwidgets` e `python3-pyside6.qtsvg` (pré-visualizações), `sddm` e `kde-config-sddm`, `pkexec`.

Execução: procurar **Mainuan Aparência** no menu, ou `mainuan-aparencia` no terminal.

## Compilar o pacote

```
./build-deb.sh
```
Gera `build/mainuan-aparencia_<versão>.deb` (precisa de `dpkg-deb`).

## Estrutura

```
DEBIAN/                         controlo do pacote (control, postinst, postrm)
usr/bin/mainuan-aparencia       arranque
usr/lib/mainuan-aparencia/      helper.py (único passo com direitos de administrador, via pkexec)
usr/share/mainuan-aparencia/
    python/mainuan_aparencia/   lógica (temas, SDDM, pré-visualizações, traduções)
    qml/                        interface (páginas e componentes)
    layouts/                    scripts dos layouts do desktop
    wallpapers/                 wallpapers Mainuan
usr/share/polkit-1/actions/     ação polkit do helper
usr/share/applications|icons|metainfo/   atalho, ícones e metadados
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
