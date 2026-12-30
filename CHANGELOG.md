# Changelog

Formato: una sezione per versione, la piu' recente in alto. Schema MAJOR.MINOR.PATCH:
MINOR per i passi con funzioni nuove, PATCH per le sole correzioni.

## v0.19.0 (in lavorazione)

- Prima versione per Linux, provata su GNOME con Wayland (la barra passa da XWayland): barra, cartelle, stili, impostazioni, Clipboard, temi di icone, avvio di app .desktop, programmi, file e link, avvio automatico all'accesso. La configurazione sta in ~/.config/dock.
- Le funzioni di sistema si scelgono in sysapi.py: winapi.py e tasks.py su Windows, linuxapi.py e linuxtasks.py su Linux.
- Linux: un clic fuori da un menu o da un pannello lo chiude, anche sul desktop (linuxcatcher.py). Quel clic non arriva alla finestra sottostante.
- Linux: con "Nascondi automaticamente" la barra riappare portando il mouse sul bordo, nel tratto dove si trova, e resta visibile con il mouse tra bordo e barra o a pochi pixel di distanza, anche con "Distanza dal bordo" maggiore di 0.
- GNOME: puntino sotto le app aperte e clic che le porta in primo piano o le riduce a icona, con l'estensione di GNOME Shell in gnome-extension/ (GNOME 46-51).
- Linux, GNOME: scorciatoie globali dei plugin (Ctrl+Shift+V per gli appunti) tramite la stessa estensione. Dopo l'aggiornamento va reinstallata con `python3 gnome-extension/install.py`, poi bisogna uscire dalla sessione e rientrare.
- Linux: plugin Programmi installati (app di sistema, dell'utente e Flatpak, con versione e dimensione; la disinstallazione passa da Software) e Avvio automatico (voci dell'utente e di sistema, senza sudo).
- Linux: con "Nascondi automaticamente" dock.log registra le comparse brevi della barra, con gli ultimi eventi del mouse.
- GNOME: avviato all'accesso, il dock aspetta che GNOME comunichi la scala dello schermo; prima poteva partire a meta' grandezza e restarci.
- Se lo schermo salvato ha cambiato nome, il dock tiene la sua posizione sullo schermo principale.
- Il dock segue gli schermi che si scollegano e ricollegano (sospensione, monitor spento) e ricalcola la sua posizione; prima la barra poteva finire fuori posto o non riapparire piu'.
- GNOME: con un pannello o un menu del dock aperto, la barra superiore e Dash to Dock restano visibili.
- GNOME: con "Nascondi automaticamente" la barra non si nasconde piu' sotto il mouse ai primi passaggi dopo l'accesso, o dopo un cambio di scala.
- Puntino delle app aperte anche dentro le cartelle, e sulla cartella che ne contiene almeno una. Il clic su un'app gia' aperta la porta in primo piano o la riduce a icona, come sulla barra; Maiusc+clic apre una nuova istanza.
- "Apri al passaggio del mouse" vale anche dentro le cartelle: la sosta su una sottocartella la apre, quella sul percorso in alto torna indietro. Dopo ogni apertura il mouse deve muoversi prima di aprirne un'altra.
- Una cartella del disco trascinata sul dock, o aggiunta dal menu, e' subito dinamica (mostra il contenuto nel pannello); la spunta nelle Proprieta' la riporta a semplice collegamento. Le icone gia' presenti non cambiano.
- Se dock.json cambia da fuori (editor, script) il dock lo rilegge da solo entro un secondo; prima, alla prima app aperta, sovrascriveva quelle modifiche.
- Linux: app, file e link aperti dal dock hanno un'unita' systemd propria e restano aperti quando il dock si chiude o si riavvia.
- Linux: per aggiungere un'applicazione al dock o all'avvio automatico si sceglie da un elenco dei programmi installati, Flatpak compresi, con icona e ricerca; "Altro file..." resta per i programmi fuori dall'elenco.
- Linux: le app installate mentre il dock e' aperto hanno subito la loro icona; prima restava quella generica, anche dopo un riavvio.
- Fedora: pacchetto RPM (build_rpm.py) con voce nel menu delle app ed estensione di GNOME. Il dock installato dal pacchetto controlla le nuove versioni, verifica lo SHA256 dell'RPM, lo installa chiedendo la password e si riavvia.
- Fedora: con un pacchetto di prova la finestra Informazioni mostra anche il numero della prova ("0.19.0 wip25"), scritto pure in dock.log all'avvio.
- Non ancora disponibile su Linux: sfocatura (Acrylic, Sfocato e Mica).
- Windows: cambia solo un testo, "Segui il tema del sistema" al posto di "Segui il tema di Windows".

## v0.18.4 (28-12-2026)

- Le icone trascinate sulla barra tornavano al loro posto: di nuovo funzionanti il riordino, lo spostamento in una cartella del dock, l'uscita da una cartella e la cartella creata trascinando un'icona su un'altra. Il difetto c'era nei sorgenti pubblicati dalla 0.18.2 in poi.
- Plugin e separatori trascinati sopra un'altra icona o una cartella si riordinano soltanto: stanno solo sulla barra.
- Icona trascinata su un'altra icona: il dock chiede prima il nome e crea la cartella solo con OK; con Annulla le icone restano dov'erano.

## v0.18.3 (23-12-2026)

- Il progetto si e' spostato su GitHub in deartibusnovis: i sorgenti sono pubblici in github.com/deartibusnovis/dock-launcher. Controllo degli aggiornamenti, "Informazioni sul dock" e installer usano i nuovi indirizzi.
- Clipboard: il salvataggio della cronologia su disco e' spento di default su tutti i PC; si attiva dalle impostazioni del plugin. Chi lo ha gia' attivo nella configurazione lo mantiene.

## v0.18.2 (22-12-2026)

- Collegamenti (.lnk, .url) trascinati sul dock o in una sua cartella: oltre alla copia di prima si possono spostare. Impostazione "Collegamenti trascinati" (menu Dock e Impostazioni > Comportamento): Copia (predefinita), Sposta, Chiedi ogni volta (menu al rilascio). Al rilascio Maiusc sposta e Ctrl copia, qualunque sia l'impostazione.
- Lo spostamento lo fa il dock, non Explorer: l'originale finisce nella cartella del dock, mai nel Cestino. Se non riesce (per esempio i collegamenti del desktop pubblico) il dock fa una copia e lo avvisa con una finestra.
- Dopo un trascinamento da fuori in una cartella (sulla barra o nel pannello) la cartella viene riordinata per nome; se ha "Mantieni ordinata" vale il suo criterio.
- I file che non sono collegamenti vengono sempre solo aggiunti come riferimento, mai spostati.

## v0.18.1 (18-12-2026)

- Stili della barra (menu Dock > Stile e Impostazioni > Aspetto, con anteprima dal vivo): Vetro (il materiale di prima: Acrylic, sfocato, solo tinta, trasparente), Flat, Gradiente, Minimal, Mica (materiale di sistema di Windows 11, con ripiego su Acrylic), Ripiano 3D (piano in prospettiva con spigolo luminoso e riflesso delle icone, che poggiano a meta' ripiano; solo con il dock in basso) e Immagine (un'immagine scelta dall'utente, stirata a 9 fette).
- Il materiale (menu Dock > Materiale, prima "Sfondo") vale per Vetro e Ripiano 3D: con Acrylic o Sfocato il ripiano diventa di vetro, con la sfocatura ritagliata sulla sua forma; Solo tinta lo rende pieno, Trasparente ne disegna solo i contorni. Per gli altri stili la voce e' disattivata.
- Parametri comuni agli stili: opacita', raggio degli angoli, colore e spessore del bordo, ombra. Il tema "Segui il tema di Windows" vale per tutti gli stili.

## v0.18.0 (18-12-2026)

- Menu "Ordina" al posto di "Ordine alfabetico" (cartelle sulla barra, sottocartelle e sfondo dei pannelli): nome A-Z o Z-A, aggiunte di recente o da piu' tempo, piu' usate, usate di recente; opzioni "Cartelle prima" e "Mantieni ordinata", che salva la scelta per la cartella e la riapplica a ogni aggiunta o avvio.
- Il dock registra per ogni voce data di aggiunta, numero di avvii e ultimo avvio. Per le voci gia' presenti la data di aggiunta e' quella di creazione del file a cui puntano.
- "Esegui come amministratore" nel menu del tasto destro delle app, sulla barra e nei pannelli: apre sempre una nuova istanza con la richiesta UAC di Windows. Scorciatoia Ctrl+Maiusc+clic. Opzione per singola icona nelle Proprieta': "Avvia sempre come amministratore".

## v0.17.5 (17-12-2026)

- App gia' aperte: Maiusc+clic e clic centrale aprono una nuova istanza anche dai pannelli delle cartelle (prima solo sulla barra).
- Voce "Nuova finestra" nel menu del tasto destro delle app (sulla barra quando l'app e' aperta, sempre nei pannelli).
- Opzione per singola icona nelle Proprieta': "Apri sempre una nuova finestra", utile per terminali e PowerShell: il clic normale apre sempre una finestra nuova.
- Icone dei collegamenti Internet (.url, per esempio i giochi Steam con steam://rungameid/...): ora vengono lette dal campo IconFile del collegamento, prima comparivano vuote.

## v0.17.4 (15-12-2026)

- Aggiornamenti molto piu' veloci: i temi di icone sono nel pacchetto come un unico zip ciascuno (4 file invece di circa 11.000). Il dock li estrae in %LOCALAPPDATA%\DockLauncher\themes solo quando lo SHA256 dello zip cambia, in sottofondo; le icone gia' scelte dai temi vengono ritrovate nella nuova posizione.

## v0.17.3 (15-12-2026)

- Nuovo testo nel pannello "Informazioni sul dock": "Created, designed and built by Roberto Agria, with some outside help".

## v0.17.2 (15-12-2026)

### Correzioni
- Trascinando un collegamento da Explorer o dal desktop sul dock, il file d'origine finiva nel Cestino: il dock accettava il drop come spostamento. Ora i drop esterni sono accettati come collegamento o copia, e Explorer non tocca l'originale.
- I .lnk e .url trascinati vengono copiati in %APPDATA%\dock\links\trascinati: la voce del dock funziona anche se poi il collegamento viene cancellato dal desktop.

### Aggiornamenti (passo 18)
- Il dock controlla una volta al giorno se su GitHub c'e' una versione nuova (repository pubblico delle Release). Se c'e', notifica dalla tray e voce "Aggiorna a vX.Y.Z..." nel menu: il dialogo mostra le note e propone Aggiorna, Piu' tardi o Salta questa versione.
- "Aggiorna" scarica l'installer, ne verifica lo SHA256 con quello pubblicato, lo avvia in modalita' silenziosa e il dock riparte da solo a fine installazione. Dai sorgenti apre solo la pagina della release.
- Opzione "Controlla aggiornamenti" (menu Dock e Impostazioni) e voce "Controlla aggiornamenti ora".

## v0.17.1 (03-12-2026)

- Istanza unica: avviando il dock quando e' gia' attivo (icona sul desktop, menu Start) non parte una seconda copia vuota, ma quella esistente ricompare per qualche secondo anche se nascosta dall'autohide. Opzione "Consenti piu' istanze" (menu Dock e Impostazioni, spenta di default) per il comportamento precedente.
- Autohide: se il mouse resta sul bordo e la barra non ricompare, una riga di diagnosi nel log (al massimo una al minuto).

## v0.17.0 (02-12-2026)

### Cartelle
- Voce "Ordine alfabetico" che mette in ordine di nome (senza distinguere maiuscole e minuscole) le icone contenute in una cartella: nel menu della cartella sulla barra, nel menu sullo sfondo del pannello della cartella aperta e nel menu di una sottocartella dentro il pannello.

### Temi di icone (passo 17)
- Papirus (GPL-3): tema completo per il dock, icone SVG 64x64 di apps e places; si installa con "themes.py install-papirus".
- Twemoji (grafica CC-BY 4.0): set di emoji per il selettore di icone, come Fluent 3D; si installa con "themes.py install-twemoji".
- Entrambi inclusi nel pacchetto di installazione, con i testi delle licenze nella cartella "licenses".

## v0.16.0 (02-12-2026)

### Cartelle (passo 16)
- Trascinando un'icona sulla parte centrale di un'altra icona della barra (app, file o link) quella viene evidenziata e al rilascio diventa una cartella che contiene entrambe; si apre subito il dialogo per il nome ("Nuova cartella"). Verso i bordi dell'icona resta il riordino normale. Vale anche per le icone trascinate fuori da una cartella.

## v0.15.1 (29-11-2026)

- Licenza MIT per il codice del dock (LICENSE), mostrata dall'installer.
- Testi completi delle licenze di terze parti nella cartella "licenses" del programma (GPL-3 di WhiteSur, MIT di Fluent Emoji).
- Prima versione pubblicata anche su github.com/deartibusnovis/dock-launcher-releases (solo installer).

## v0.15.0 (29-11-2026)

### Pacchetto di installazione (passo 15)
- build.py crea DockLauncher-Setup-x.y.z.exe: dock impacchettato con PyInstaller (niente Python sul PC di destinazione), plugin Clipboard, Programmi installati e Avvio automatico, temi WhiteSur e Fluent 3D gia' inclusi.
- Installazione per il solo utente in %LOCALAPPDATA%\Programs\DockLauncher, senza permessi di amministratore; collegamento nel menu Start, avvio con Windows facoltativo, disinstallazione da "Programmi installati" con la scelta se tenere o cancellare %APPDATA%\dock.
- Configurazione iniziale vuota (Esplora file e i tre plugin); un dock.json esistente non viene toccato.
- I temi si cercano anche tra le risorse del pacchetto; l'avvio con Windows punta all'eseguibile; DOCK_HOME sostituisce %APPDATA%\dock per le prove.

## v0.14.2 (29-11-2026)

- Anteprima dei video con l'audio, allo stesso volume moderato dei file audio.
- I dialoghi del dock (Aggiungi, Proprieta', conferme) si aprono al centro dello schermo invece che a ridosso del dock.

## v0.14.1 (29-11-2026)

- Correzione (regressione della v0.12.2): le voci dei sottomenu del dock (es. Aggiungi > Cartella del dock, Nascondi automaticamente > Attivo) non facevano nulla, perche' il sottomenu veniva portato in primo piano e il menu padre si disattivava. Ora solo i menu principali vanno in primo piano.
- Anteprima: un file video o audio non leggibile (es. registrazione interrotta dello Strumento di cattura) mostra "File non riproducibile" invece di restare in caricamento; il log riporta il percorso.

## v0.14.0 (29-11-2026)

### Anteprime (passo 14)
- Anteprima di immagini, video e audio (preview.py, Qt Multimedia con FFmpeg, senza programmi esterni) sulle icone di file dei pannelli, anche nelle cartelle dinamiche come Download, e sulle voci "file" della Clipboard.
- Video: senza audio, dal 10% della durata, in loop, con nome, durata e risoluzione. Audio: copertina, titolo, artista, durata e barra di avanzamento, a volume moderato.
- Si apre con la sosta del mouse, la barra spaziatrice o la voce "Anteprima" del menu destro.

## v0.13.0 (29-11-2026)

### Clipboard (passo 13)
- Anteprima ingrandita delle immagini: sosta del mouse sulla riga, barra spaziatrice sulla riga selezionata o "Mostra ingrandita" dal menu. La finestra compare accanto al pannello, al massimo al 60% dello schermo, con le dimensioni in pixel, e non prende focus ne' clic.

## v0.12.5 (29-11-2026)

- Correzione: le cartelle dinamiche con molte foto (es. Download) erano lente a ogni apertura. Le miniature delle foto si decodificano gia' ridotte (rispettando la rotazione EXIF) e la cache su disco non si rompe piu' con i profili colore malformati; i file di cache illeggibili vengono rigenerati.

## v0.12.4 (29-11-2026)

- Correzione: l'etichetta col nome della cartella o del plugin finiva sotto il pannello aperto. Ora il pannello si apre sopra l'etichetta (o sotto, con il dock in alto).

## v0.12.3 (29-11-2026)

- Correzione: il tooltip delle icone nei pannelli compariva come un riquadro nero illeggibile. Ora ha sfondo scuro pieno e testo chiaro, e compare solo quando il nome sotto l'icona e' troncato.

## v0.12.2 (27-11-2026)

- Correzione: i menu del dock (barra, pannelli, tray) non si chiudevano cliccando fuori, su un'altra applicazione o sul desktop. Ora il menu prende il primo piano e si chiude al clic esterno.

## v0.12.1 (26-11-2026)

- Correzione: i dialoghi del dock (conferma di rimozione, proprieta', icone, messaggi) potevano aprirsi sotto il dock o il pannello, che sono sempre in primo piano, e il dock sembrava bloccato. Ora ogni dialogo si apre sopra e in primo piano.

## v0.12.0 (26-11-2026)

### Cartelle (passo 12)
- Le icone del pannello di una cartella si trascinano sulla barra del dock, nel punto della linea di inserimento, o su un'altra cartella del dock. Il pannello resta aperto durante il trascinamento e si aggiorna a spostamento concluso. Le cartelle dinamiche restano in sola lettura.

## v0.11.1 (26-11-2026)

- Con un pannello aperto (cartella o plugin), fermandosi col mouse su un'icona senza pannello (app, file, link) il pannello si chiude dopo la breve sosta di cambio.

## v0.11.0 (25-11-2026)

### Pannelli (passo 11)
- Chiusura automatica dei pannelli (cartelle e plugin) quando il mouse resta fuori dal pannello e dalla barra per un ritardo regolabile (preferenza "Chiudi i pannelli quando il mouse esce", default 600 ms; anche dal menu Pannelli).
- Il pannello resta aperto con menu o dialoghi aperti, durante i trascinamenti e quando c'e' testo nel campo di ricerca.

## v0.10.4 (25-11-2026)

- Il cambio di pannello al passaggio del mouse e l'apertura al passaggio del mouse valgono anche per i plugin con pannello (Clipboard, Programmi installati, Avvio automatico), non solo per le cartelle.

## v0.10.3 (25-11-2026)

- Correzione: il clic sull'icona chiude il pannello aperto anche per i plugin (Clipboard, Programmi installati, Avvio automatico).

## v0.10.2 (25-11-2026)

- Correzione: cliccando sull'icona di una cartella gia' aperta (anche aperta dal passaggio del mouse) il pannello si chiude invece di riaprirsi.

## v0.10.1 (25-11-2026)

- Correzione: con lo sfondo "Trasparente" i colori attivo/inattivo erano ignorati; ora il colore dello stato attuale viene disegnato (es. trasparente da inattivo, velato quando il mouse e' sul dock).

## v0.10.0 (25-11-2026)

### Plugin (passo 10)
- "Programmi installati" (come Add Or Remove Programs di True Launch Bar): elenco dal registro con versione, editore e dimensione, ricerca, disinstallazione con conferma, apertura della cartella, pulsante App di Windows.
- "Avvio automatico" (come Startup Manager): voci di Run e cartelle Esecuzione automatica, attivazione e disattivazione compatibili con Gestione attivita', rimozione (cartella: nel Cestino), aggiunta di un programma; le voci del computer sono in sola lettura.
- list_panel.py: pannello a elenco comune per i plugin di sistema.

## v0.9.0 (25-11-2026)

Prima versione numerata: raccoglie i passi 1-9.

### Base (passi 1-3b)
- Dock in Python + PySide6 con configurazione JSON (dock.json), app, file, link web, separatori e cartelle annidate.
- Icone configurabili da file, eseguibili e DLL; dialogo Proprieta' per ogni elemento.
- Ingrandimento stile macOS al passaggio del mouse, con etichette e rimbalzo all'avvio.
- Sfondo Acrylic, sfocato, solo tinta o trasparente; tema scuro/chiaro, tinta regolabile.
- Spostamento con trascinamento (o Alt+trascina), aggancio a filo dei bordi dello schermo.
- Menu impostazioni da icone, separatori e spazio vuoto; dialogo Impostazioni con anteprima dal vivo.

### Cartelle (passi 4, 9, 9b, 9d)
- Pannello a comparsa con navigazione tra sottocartelle, trascinamento dentro le cartelle.
- Cartelle dinamiche: mostrano il contenuto attuale di una cartella del disco.
- Importazione da True Launch Bar (tlb_import.py): cartelle visibili, ordine, icone, collegamenti copiati in %APPDATA%\dock\links.
- Cambio di pannello passando il mouse su un'altra cartella; apertura al passaggio del mouse (opzionale, con ritardo).
- I pannelli prendono il focus della tastiera.

### Plugin (passi 5, 5b)
- Sistema di plugin (plugin_api.py, cartelle plugins\ e %APPDATA%\dock\plugins).
- Clipboard: cronologia configurabile, voci fissate, ricerca, scorciatoia globale attivabile (Ctrl+Shift+V), voci dei password manager cifrate con DPAPI e mascherate.

### Sistema (passi 6, 7)
- Puntino sotto le app aperte, clic per portarle in primo piano, Maiusc+clic o clic centrale per una nuova istanza.
- Icona nella tray, avvio con Windows.
- Nascondi automaticamente con ritardo regolabile.

### Aspetto (passi 8, 8b, 9c)
- Tema di icone WhiteSur e icone Fluent Emoji 3D nel selettore.
- Freccia dei collegamenti ridotta della meta'.
- Colore dello sfondo diverso con dock attivo e inattivo, con trasparenza.
- Voce "Informazioni sul dock".
