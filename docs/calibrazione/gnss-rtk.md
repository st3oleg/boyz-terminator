# GNSS RTK, Base e geofence

## Che cosa abbiamo

Il Rover usa un LC29H-DA e riceve correzioni RTCM dalla Base LC29H-BS. Le prove precedenti hanno osservato RTCM e FIX. Il FIX riportato dal ricevitore è una condizione operativa. La verifica di accuratezza richiede una posizione indipendente nota. [Verifica GNSS RTK](../gap_analisi_risoluzione_GPSRTK.md)

## Che cosa misurare

1. Annota posizione di riferimento della Base, metodo con cui è stata ottenuta e posizione fisica dell'antenna. Verifica che il Rover riceva le correzioni attuali dalla Base prevista. Segui i controlli seriale e RTCM già documentati. [Procedura RTK](../gap_analisi_risoluzione_GPSRTK.md#procedura-ripetibile)
2. Colloca l'antenna Rover sul riferimento noto o misura lo scarto fra l'antenna e il riferimento a terra. Registra una finestra di campioni a Rover fermo. Conserva coordinate, stato FIX, età RTCM, numero di satelliti e timestamp. Separa i periodi FIX e quelli degradati.
3. Ripeti dopo un riavvio e dopo il ripristino delle correzioni. Confronta posizione media, dispersione, scarto orizzontale dal riferimento e tempo di riacquisizione. Se disponi solo di una posizione approssimata, usa il test per la ripetibilità e lascia aperta la verifica di accuratezza assoluta.
4. Misura la posa dell'antenna rispetto al centro del telaio in metri. Usa il riferimento coerente quando verifichi il muso, l'ingombro e il margine dal bordo. Verifica che il geofence attivo a bordo corrisponda al perimetro autorizzato sul terreno. Dimensiona il margine con ingombro, errore di localizzazione e distanza di arresto misurata. [Verifica del geofence e riproduzione](../riproduzione-traccia.md)

| Sessione | Riferimento e origine coordinate | Durata | FIX sul totale | Età RTCM | Scarto orizzontale m | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Rover fermo |  |  |  |  |  |  |
| Dopo riavvio |  |  |  |  |  |  |
| Dopo ripristino RTCM |  |  |  |  |  |  |

Conserva i log con l'identità di Base e Rover, l'ora e i commit installati. La verifica a geofence fermo può precedere le prove di arresto in movimento. Per queste ultime applica i prerequisiti della [scheda trazione](trazione-sicurezza.md).
