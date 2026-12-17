# Analisi e verifica GPS RTK

**Aggiornato:** 10 dicembre 2026

Questa guida permette di isolare i guasti lungo la catena Base → Tailscale → Rover → ricevitore GNSS e di interpretare gli arresti RTK durante la riproduzione.

## Diagnosi rapida

Tieni il Rover fermo, con la riproduzione terminata. Esegui i controlli in ordine, sui due Raspberry indicati. Per i primi tre controlli puoi lasciare attivi i servizi. La sonda apre una connessione RTCM aggiuntiva e aspetta il primo blocco di dati per un massimo di 5 secondi dopo la connessione.

### 1. Sulla Base (`antenna`)

```bash
tailscale ip -4
systemctl is-active base.service
sudo ss -ltnp 'sport = :5000'
sudo journalctl -u base.service --since '15 minutes ago' --no-pager -n 40
python3 - 127.0.0.1 5000 <<'PY'
import socket
import sys

try:
    with socket.create_connection((sys.argv[1], int(sys.argv[2])), timeout=3) as sock:
        print("TCP aperto", flush=True)
        sock.settimeout(5)
        try:
            data = sock.recv(4096)
        except socket.timeout:
            sys.exit("Nessun byte RTCM entro 5 s")
        print(f"Byte RTCM ricevuti: {len(data)}")
except OSError as exc:
    sys.exit(f"Errore TCP: {exc}")
PY
```

Annota l'IP Tailscale. Attesi `active`, una porta `5000` in ascolto e un conteggio di byte maggiore di zero. Il test locale usa la configurazione standard, con la Base in ascolto su tutte le interfacce. Se `ss` mostra un bind a un singolo indirizzo, usa quell'indirizzo nella sonda. Se non c'è ascolto, leggi i log di avvio di `base.service`. Se c'è ascolto ma la sonda non riceve byte, cerca errori `[SERIALE]` e verifica il ricevitore della Base.

### 2. Dal Rover (`terminator`) verso la Base

```bash
read -rp 'IP Tailscale della Base: ' BASE_IP
tailscale ping --c=3 "$BASE_IP"
```

Ripeti il blocco da `python3` a `PY` del punto 1 sostituendo `127.0.0.1` con `"$BASE_IP"` nella prima riga. Il conteggio atteso è maggiore di zero. Se i byte arrivano sulla Base ma non sul Rover, usa il messaggio della sonda per delimitare il problema. Un rifiuto della connessione indirizza verso indirizzo, porta o bind. Se la sonda scade senza mostrare `TCP aperto`, verifica connettività Tailscale, regole di accesso e firewall per TCP `5000`. Anche con `tailscale ping` riuscito, la porta può essere irraggiungibile. `TCP aperto` seguito da `0` indica che il peer ha chiuso prima di inviare dati. Se la connessione resta aperta senza dati, la sonda stampa `Nessun byte RTCM entro 5 s`. Se usi una porta RTCM personalizzata, sostituisci `5000` in tutti i controlli. Per controllare i tipi di messaggio RTCM usa la [diagnostica GNSS dedicata](#6-diagnostica-con-lo-script-incluso-nel-repository).

### 3. Sul Rover, leggi correzioni e stato GNSS

Con la plancia già aperta e `terminator-rover.service` attivo, campiona lo stato 12 volte. Una richiesta HTTP alla porta `8080` può avviare il servizio tramite il socket se il servizio è fermo.

```bash
systemctl is-active terminator-rover.service
sudo journalctl -u terminator-rover.service --since '15 minutes ago' --no-pager -n 60
for i in {1..12}; do
  if sample=$(curl -fsS --max-time 3 http://127.0.0.1:8080/api/map/telemetry); then
    printf '%s\n' "$sample" | python3 -c 'import json,sys; d=json.load(sys.stdin); r=d["rtcm"]; print("GNSS:", d["rtk_status"], "età GGA:", d.get("fix_age_seconds"), "s | RTCM:", r["connected"], "byte:", r["bytes_received"], "età:", r["age_seconds"], "s | Abilitato:", r["enabled"], "| Errore:", r["last_error"])'
  fi
  sleep 1
done
```

Attesi `GNSS: FIX`, RTCM connesso, byte in aumento ed età basse. La riproduzione usa come limiti predefiniti **1,5 s** per il campione GNSS e **4 s** per le correzioni. Il conteggio RTCM del servizio aumenta dopo ogni scrittura riuscita sulla seriale del Rover. Il journal mostra il motivo riportato al termine della corsa.

Se la sonda riceve byte ma il server Rover non riesce a collegarsi, leggi host e porta effettivi del processo attivo. Se `BASE_RTCM_PORT` non compare, il server usa `5000`.

```bash
ROVER_PID=$(systemctl show -p MainPID --value terminator-rover.service)
if [ "${ROVER_PID:-0}" -gt 0 ]; then
  sudo grep -azE '^BASE_(TAILSCALE_HOST|RTCM_PORT)=' "/proc/$ROVER_PID/environ" | tr '\0' '\n'
fi
```

### Esiti e interventi

| Esito | Dove intervenire |
| --- | --- |
| Base inattiva, porta `5000` assente o zero byte già in locale | Verifica `base.service`, i log `[SERIALE]`, il lettore della Base e la porta configurata. Il solo messaggio `1005` conferma il riferimento della stazione. Per verificare anche le osservazioni cerca i messaggi MSM con la diagnostica dedicata. |
| Byte sulla Base, timeout o zero byte dal Rover | Controlla l'IP Tailscale attuale, la porta `5000`, il bind della Base e le regole di accesso. Nella prova precedente l'indirizzo LAN andava in timeout e Tailscale funzionava. |
| Byte nella sonda Rover, `Abilitato: False` o errore di connessione nel server | Verifica `BASE_TAILSCALE_HOST` e `BASE_RTCM_PORT` del servizio Rover, compreso l'eventuale override nel file `rover-01.env`. Confronta host e porta con la sonda riuscita. |
| Byte nella sonda Rover, errore sulla seriale o nessun campione GGA recente | Sul Rover esegui `readlink -f /dev/serial0` e `sudo fuser -v /dev/ttyS0`. Controlla chi possiede la porta e i log. Per aprire direttamente la seriale usa la procedura dedicata, a servizio e socket fermi. |
| RTCM connesso, contatore fermo ed età che sale | Ripeti la sonda sia sulla Base sia dal Rover. Il client ritenta dopo circa 3 s in caso di chiusura o errore. Una connessione TCP aperta senza dati può restare in attesa, mentre la riproduzione scarta le correzioni scadute. |
| RTCM fresco, byte in aumento e GGA recenti, ma `DGPS` o `FLOAT` persistente | Lascia il Rover fermo con cielo libero. Se il FIX non torna, verifica messaggi 1005/MSM, ID stazione e qualità dei segnali con lo script dedicato. Il ricevitore decide lo stato RTK. Anche con il flusso attivo sono stati osservati casi di FLOAT persistente. |
| Base online sull'Hub o uplink HTTP `401` | Lo stato Hub e il token HTTP riguardano il canale di stato. Per le correzioni verifica il flusso RTCM su TCP `5000`. |

Durante la riproduzione supervisionata, la perdita di `FIX` o di correzioni valide porta subito i comandi a zero. Se i dati tornano validi prima dell'arresto e la presenza operatore resta attiva, la corsa riprende con la rampa. Se la stessa anomalia dura oltre 1 s, la corsa termina. Al ritorno del FIX usa **Riprendi traccia** quando disponibile. Il Rover verifica due nuovi FIX a motori fermi. Vedi la [guida di riproduzione](riproduzione-traccia.md#riprendere-dopo-un-arresto).

## Configurazione osservata

| Elemento | Base | Rover |
|---|---|---|
| Host Raspberry Pi | `antenna` | `terminator` |
| Hardware | Raspberry Pi 4 Model B Rev 1.5 + Waveshare LC29H-BS | Raspberry Pi 4 Model B Rev 1.5 + Waveshare LC29H-DA |
| Collegamento HAT | Innestato sul GPIO del Pi | Innestato sul GPIO del Pi |
| Porta seriale osservata | `/dev/serial0` → `/dev/ttyS0` | `/dev/serial0` → `/dev/ttyS0` |
| Servizio principale osservato | `base.service` | test manuale `test_rtk_serial_link.py` |

La documentazione Waveshare indica che il jumper UART va impostato nella posizione prevista per Raspberry Pi (B nella guida Waveshare). La posizione fisica del jumper e il corretto contatto/innesto non sono stati verificati a distanza: controllarli visivamente a robot spento. Non collegare contemporaneamente più programmi alla seriale GNSS.

## Che cosa è stato verificato

1. **Base attiva:** `base.service` risultava `active (running)` ed eseguiva `/home/antenna/Documents/base_manager.py` da `/home/antenna/Documents`.
2. **RTCM generato dalla Base:** il log riportava messaggi 1005; il server esponeva RTCM TCP sulla porta 5000 e API HTTP sulla 8080.
3. **Rete:** il tentativo verso l'indirizzo LAN `192.168.1.13:5000` dal Rover era andato in timeout. La connessione all'indirizzo Tailscale della Base sulla porta 5000 riusciva. Ricavare sempre l'indirizzo Tailscale corrente, perché può cambiare.
4. **Trasporto e integrità RTCM:** in una cattura di 10 secondi il Rover ha ricevuto 5204 byte, con 10 messaggi 1005 e 9 ciascuno dei tipi 1074, 1084, 1094, 1114 e 1124; CRC errati: 0.
5. **Ricevitore Rover:** il test seriale ha mostrato porta aperta, RTCM connesso, byte scritti in aumento e correzioni fresche. La soluzione è passata da DGPS a FLOAT e poi a FIX, con 38 satelliti segnalati. Nei log inviati il FIX è rimasto presente per il campione mostrato; l'età correzioni era circa 0,1–0,7 s e non erano riportati errori.

Queste prove dimostrano la ricezione di correzioni RTCM valide e un RTK FIX riportato dal ricevitore durante il test. **Non dimostrano ancora accuratezza su un punto noto, stabilità prolungata/in movimento o sicurezza per la guida autonoma.**

## Traccia FIX_1 e Pure Pursuit

La missione `missions/Fix_1.json` contiene 86 punti segnalati dall'utente come acquisiti tutti in `FIX`. È stata copiata in `webots/controllers/rover_bridge/missions/Fix_1.json` per una simulazione offline con GPS/IMU e motori Webots. Nella simulazione l'etichetta FIX della traccia rappresenta disponibilità di correzioni: Webots non riceve RTCM binario né parla NTRIP.

La traccia precede il salvataggio delle potenze motore e quindi non è utilizzabile per stimare la curva comando/velocità. Le nuove prove con campi motore e trim zero sono descritte in [Calibrazione motori e dati delle tracce](calibrazione-motori-e-tracce.md). Il modulo Pure Pursuit condiviso calcola la geometria; Webots usa attuatori simulati, mentre `modules/follow_route.py` passa comandi sperimentali al driver reale in una prova supervisionata. I dettagli operativi della simulazione sono nel [README Webots](../../webots/README_webots.md).

## Nota importante su NTRIP

La configurazione osservata non usa un client/server NTRIP: `base_manager.py` inoltra frame RTCM grezzi su una connessione TCP privata tramite Tailscale (`porta 5000`). NTRIP è un protocollo distinto (tipicamente HTTP con mountpoint/autenticazione). In questa configurazione, verificare “NTRIP” non è corretto: si devono verificare Base RTCM, trasporto TCP, scrittura seriale e stato GNSS del Rover.

## Procedura ripetibile

Eseguire i comandi sul Pi indicato. Non incollare il prompt (`antenna@...$`) insieme al comando.

### 1. Identità e seriale, su entrambi i Pi

```bash
cat /proc/device-tree/model; echo
uname -a
ls -l /dev/serial*
readlink -f /dev/serial0
```

Risultato atteso per la configurazione già osservata: Raspberry Pi 4 Model B Rev 1.5 e `/dev/serial0` risolto in `/dev/ttyS0`.

### 2. Stato Base e log RTCM

Sul Pi `antenna`:

```bash
sudo systemctl status base.service --no-pager
sudo systemctl show base.service -p ExecStart -p WorkingDirectory
sudo journalctl -u base.service --since "5 minutes ago" --no-pager | grep -E '\[RTCM\]|\[SERIALE\]|RTCM 100[56]'
sudo ss -lntp | grep -E ':5000|:8080'
```

Il log `Posizione da RTCM 1005` prova che la Base decodifica il riferimento della stazione, ma da solo non prova che i messaggi di osservazione arrivino al Rover. Il server dovrebbe ascoltare su TCP 5000 e HTTP 8080.

### 3. Connettività Base → Rover

Sul Pi Base trovare l'indirizzo Tailscale corrente:

```bash
tailscale ip -4
```

Sul Rover sostituire `<IP_TAILSCALE_BASE>` con quel valore:

```bash
nc -vz -w 3 <IP_TAILSCALE_BASE> 5000
```

Atteso: `succeeded`. Se si usa la LAN, verificare prima che i due Pi siano sulla stessa rete e usare l'IP LAN attuale della Base. Un test TCP riuscito verifica solo la porta, non i byte RTCM.

### 4. Osservare i byte RTCM dal Rover

Questo controllo riceve alcuni secondi di flusso TCP. Interrompere dopo circa 10 secondi con `Ctrl+C`; il conteggio byte deve essere maggiore di zero. Il test dettagliato CRC/message-type già eseguito ha dato 5204 byte, messaggi 1005/1074/1084/1094/1114/1124 e zero errori CRC.

```bash
python3 -c 'import socket,time; s=socket.create_connection(("<IP_TAILSCALE_BASE>",5000),3); s.settimeout(1); end=time.monotonic()+10; n=0
while time.monotonic()<end:
 try: d=s.recv(4096)
 except socket.timeout: continue
 if not d: break
 n+=len(d)
print("byte RTCM ricevuti:",n); s.close()'
```

Per ripetere la verifica CRC e il conteggio per tipo RTCM, usare lo script/one-liner Python con parser CRC-24Q eseguito nel test originale; il risultato di riferimento è riportato sopra. Un `nc` riuscito o byte non nulli non sostituiscono la verifica del CRC.

### 5. Test seriale GNSS/RTCM sul Rover

Prima accertarsi che nessun altro processo stia usando la porta. Il comando seguente usa un test manuale citato nelle prove precedenti, ma `tests/test_rtk_serial_link.py` **non è incluso in questo repository**: verificarne la presenza sul Raspberry prima di eseguirlo.

```bash
sudo fuser -v /dev/ttyS0
python3 /home/terminator/Documents/tests/test_rtk_serial_link.py
```

Tenere il Rover fermo, antenna con cielo libero e test in esecuzione. Lasciare osservare per almeno alcuni minuti o fino a FIX stabile, poi terminare con `Ctrl+C`. Le colonne da controllare sono:

- `seriale=OK`;
- `RTCM=connesso` e `byte_scritti` in aumento;
- `eta_correzione` bassa e aggiornata;
- `GNSS=FLOAT` durante la convergenza, poi `GNSS=FIX` persistente;
- `errore=—`.

Se la porta è occupata, individuare il processo prima di terminare servizi. Non eseguire il server completo del rover solo per questo controllo se non è necessario: può inizializzare altri sottosistemi, inclusi i motori.

### 6. Diagnostica con lo script incluso nel repository

Con il Rover fermo, chiudi l'eventuale server avviato a mano. Lascia la Base accesa. Sul Raspberry Rover ferma socket e servizio per liberare la seriale, poi avvia la cattura.

```bash
read -rp 'IP Tailscale della Base: ' BASE_IP &&
test -n "$BASE_IP" &&
cd /home/terminator/Documents &&
sudo systemctl stop terminator-rover.socket terminator-rover.service &&
python3 tools/diagnose_gnss.py --base "$BASE_IP" --port 5000 --seconds 180
```

Lo script usa lo stesso lettore GNSS e client RTCM del server. Le correzioni continuano ad arrivare al ricevitore durante la cattura. La pagina del Rover resta offline e il report JSON viene stampato alla fine. Per ripristinare l'apertura dall'Hub, esegui `sudo systemctl start terminator-rover.socket`.

| Campo | Come usarlo |
| --- | --- |
| `gga_quality_4_fix_5_float`, `gga_hdop_median` | Contano gli stati riportati dal ricevitore e riassumono la geometria orizzontale. |
| `rtcm_transport`, `rtcm_message_counts` | Mostrano byte scritti sulla seriale, freschezza a fine cattura e presenza di riferimento 1005 e osservazioni MSM. |
| `gga_differential_station_reported`, `gga_differential_age_reported`, `rtcm_station_ids` | Confronta la stazione e l'età differenziale dichiarate dal ricevitore con l'ID RTCM. Campi GGA assenti lasciano il controllo inconcludente. |
| `gsa_used_latest`, `gsv_cn0_dbhz`, `rtcm_msm_satellite_slots_latest` | Confronta i satelliti usati dal Rover con gli slot RTCM e osserva il livello dei segnali sul Rover. ID NMEA e slot RTCM possono seguire numerazioni diverse. |
| `rtcm_msm4_by_message_and_signal_id` | Riassume intensità del segnale, fase mancante e flag di mezzo ciclo nei messaggi della Base. |
| `rtcm_msm4_phase_by_satellite` | Indica se le anomalie si concentrano su pochi satelliti. Il contatore dei cali di aggancio confronta due frame consecutivi dello stesso tipo, per la stessa stazione, satellite e segnale, quando entrambi riportano fase. Un calo è un indizio di discontinuità. |

La lettura per satellite è stata verificata con frame simulati. Il collaudo sul Raspberry di questo blocco resta da eseguire.

## Verifica del 27 novembre 2026

- Durante il FLOAT sono arrivati RTCM 1005 e MSM4. Il ricevitore Rover riportava correzioni di 1–2 s e stazione `3335`, lo stesso ID presente nei frame RTCM.
- Il FLOAT si è ripresentato con il server precedente avviato da terminale. Una prova in un punto più aperto è rimasta in FLOAT per tutti i 120 campioni. La causa del FLOAT persistente in quelle prove resta indeterminata.
- Dopo la reinstallazione e l'attivazione del socket, il server aggiornato si è avviato alla richiesta della pagina. L'operatore ha confermato un FIX stabile per diversi minuti e il ritorno al FIX dopo la prova di avvio dall'Hub. La prova riguardava il riavvio del servizio con il Rover fermo.
- Scatter Analysis mostrava 267 campioni Rover, CEP di 1,1 cm e 2DRMS di 2,7 cm, con i grafici in centimetri. Questi valori descrivono la dispersione intorno al centro della serie. L'accuratezza assoluta richiede una misura su un punto noto.

## Arresto in FLOAT del 10 dicembre 2026

- Alle 11:54:52 il journal Rover ha registrato `[REPLAY] Arresto: RTK FIX assente (stato FLOAT)`. La mappa mostra lo stato GNSS più recente. Una volta tornato il FIX può quindi mostrarlo mentre la corsa precedente resta terminata.
- Al controllo successivo il Rover riportava `FIX`, età GGA di circa `0,41 s`, RTCM connesso, età delle correzioni di circa `0,26 s` e nessun errore RTCM. La Base risultava attiva e la porta `5000` era raggiungibile anche tramite il relay Tailscale. Senza campioni RTCM all'ora dell'arresto, la causa del passaggio a FLOAT rimane indeterminata.
- Il messaggio ricorrente `Uplink HTTP 401` riguarda l'invio dello stato dal Rover alla Base. Nel controllo successivo coesisteva con RTCM attivo e GNSS in FIX.

## Interpretazione rapida

| Evidenza | Che cosa dimostra | Che cosa non dimostra |
|---|---|---|
| Base logga RTCM 1005/1006 | Presenza del riferimento Base | Osservazioni RTCM ricevute dal Rover |
| Porta 5000 raggiungibile | Percorso TCP aperto | Dati RTCM validi |
| Byte e CRC validi, tipi MSM presenti | Flusso di correzioni integro fino al client | Che il ricevitore le abbia applicate |
| `byte_scritti` sale e correzioni fresche | I byte vengono inoltrati alla seriale Rover | Accuratezza assoluta della posizione |
| `GNSS=FIX` stabile | Il ricevitore dichiara RTK fixed | Accuratezza verificata o comportamento affidabile in movimento |

## Verifiche ancora necessarie per validare Pure Pursuit sul veicolo

- Provare la posizione Rover su un punto di coordinate note e misurare errore e ripetibilità.
- Registrare una sessione più lunga, includendo eventuale perdita/ripristino rete e passaggio FIX/FLOAT.
- Ripetere con Rover in movimento e verificare frequenza, timestamp, qualità, latitudine/longitudine e salti di posizione.
- Confermare montaggio e orientamento delle antenne, cielo libero, cavi e jumper UART; per il FIX usare le condizioni raccomandate dal produttore.
- Per il controllore Pure Pursuit, considerare valido il fix solo con qualità FIX e dati recenti; passare a arresto controllato quando FIX o correzioni diventano obsoleti. Validare prima con motori disabilitati/robot sollevato e un arresto indipendente.

## Riferimenti hardware

- [Waveshare LC29H GPS HAT](https://www.waveshare.com/lc29h-gps-hat.htm)
- [Waveshare Wiki: LC29H(X) GPS/RTK HAT](https://www.waveshare.com/wiki/LC29H%28XX%29_GPS/RTK_HAT)
- [Quectel LC29H RTK Application Note](https://quectel.com/content/uploads/2024/02/Quectel_LC29HBACADA_DRRTK_Application_Note_V1.0.pdf)
- [Quectel LC29H Hardware Design](https://quectel.com/content/uploads/2024/02/Quectel_LC29H_Series_Hardware_Design_V1.0.pdf)

