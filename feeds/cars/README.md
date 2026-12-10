# Mica's Autonieuws — liefhebberseditie

Deze feed gebruikt **AutoWeek als hoofdbron voor nieuws** en vult die alleen aan met unieke liefhebberscontent van andere bronnen. De extra bronnen leveren dus geen tweede algemene nieuwsstroom.

## Wat komt erin?

- AutoWeek: gewone autonieuwsartikelen, met het bestaande filter tegen routinematige EV-consumentencontent.
- Autoblog: o.a. `#MijnAuto`, Foto van de Maand, aankoopadvies, youngtimer/oldtimer- en terugblikcontent.
- Auto Motor Klassiek: Nederlandse klassiekers, youngtimers, eigenaarsverhalen, techniek en koopadvies via de [officiële RSS](https://amklassiek.nl/feed/). Geen motorfietsen, evenementen of advertenties.
- The Autopian: geselecteerde historische verhalen, ontwerp/techniek en projecten via de [officiële RSS](https://www.theautopian.com/feed/). Het algemene label `Car News` is op zichzelf niet genoeg. Bijdragen met `nosyndication` komen niet in de feed.
- PistonHeads: PH Heroes, Used Buying Guides, Six of the Best, Shed of the Week en geselecteerde Spotted/Brave Pill-content.
- Autovisie staat uit na aanhoudende HTTP 403 op alle vijf rubriekfeeds. Er is geen alternatief toegangspad ingesteld.
- De Hagerty HTML-rubrieken staan uit vanwege de [gebruiksvoorwaarden voor geautomatiseerde toegang](https://www.hagerty.com/legal). Dit haalt ook enkele collector-market- en onderhoudsartikelen weg. Die dekking is niet volledig vervangen.

Extra bronnen worden **agressief op EV-content gefilterd**. Belangrijk EV-industrienieuws kan nog steeds via de gefilterde AutoWeek-hoofdfeed binnenkomen.

De nieuwe RSS-bronnen leveren alleen linkverwijzingen met titel, datum en herkomst, zonder uitgeverstekst, afbeeldingen of artikel-HTML. De generator selecteert uit de afgelopen 30 dagen, met maximaal acht items van Auto Motor Klassiek en vijf van The Autopian per run. AutoWeek en de bestaande aanvullingen winnen bij overlap. De nieuwe bronnen respecteren hun robotsbestand en volgen geen redirects. Bij een blokkade, lege feed of andere fout gaat de rest van de feed door.

## Feed voor Inoreader

```text
https://raw.githubusercontent.com/MicaLovesKPOP/micas-space/main/feeds/cars/micas-autofeed.xml
```

`curated-debug.json` toont per bron wat is behouden/geweigerd en welke artikelen als duplicaat zijn verwijderd. Daardoor kunnen de regels later eenvoudig op smaak worden bijgesteld.

## Lokale controles

Na installatie van `feedparser` en `beautifulsoup4`:

```sh
python -m unittest discover -s feeds/cars/tests -v
```

De tests vragen geen uitgevers op en schrijven niet naar de gepubliceerde feed.
