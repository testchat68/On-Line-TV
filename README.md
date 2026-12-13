# Балкан ТВ

Плейър за онлайн телевизии от България, Гърция и Северна Македония за **Linux Mint**, написан на Python (GTK 3 + VLC).

![Балкан ТВ](BalkanTV%20internet%20TV.png)

## Възможности

- Избор на държава и канал, добавяне, редактиране и премахване на канали
- Сила на звука, предусилване и еквалайзер със запазване на настройките
- Светодиоди за еквалайзера (червен) и за възпроизвеждането (зелен)
- Скриваем панел и цял екран, така че нищо да не пречи на картината

## Къде стоят файловете

| Файл | Място |
|---|---|
| `balkan_tv.py` (програмата) | папката `home` |
| `balkan_tv.svg` (иконата) | папката `home` |
| `balkan-tv.desktop` (шорткътът) | работният плот (Desktop) |

## Инсталиране

1. Инсталирайте нужните пакети:

```bash
sudo apt install vlc python3-vlc python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0
```

2. Копирайте `balkan_tv.py` и `balkan_tv.svg` в папката `home`.

3. Създайте шорткъта на работния плот и в менюто (поставете целия блок в терминала):

```bash
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/balkan-tv.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Балкан ТВ
Exec=python3 "$HOME/balkan_tv.py"
Icon=$HOME/balkan_tv.svg
Terminal=false
Categories=AudioVideo;Video;TV;
EOF
cp ~/.local/share/applications/balkan-tv.desktop "$(xdg-user-dir DESKTOP)/"
chmod +x "$(xdg-user-dir DESKTOP)/balkan-tv.desktop"
```

## Клавиши

| Клавиш | Действие |
|---|---|
| `Tab` | скрива или показва панела |
| `F`, `F11`, двоен клик | цял екран |
| `Esc` | изход от цял екран |
| `Space` | пусни / стоп |
| `F1`–`F9` | първите девет канала |

## Забележки

- Потоците са на трети страни. Адресите се сменят с времето и някои канали може да не работят или да са ограничени по държава.
- ERT1, ERT2 и ERT3 се отварят в браузъра чрез ERTFLIX.
- Собствените канали се пазят в `~/.config/balkan_tv/channels.json`, а настройките в `settings.json` в същата папка.
