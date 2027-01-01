# Blomster Underhåll

En egen Home Assistant-integration för husets underhåll, servicehistorik och mätarbaserade påminnelser.

## Dokumentation och kontroller

- [Arkitektur och requestflöden](docs/architecture.md)
- [Lagringsformat, kompatibilitet och återställning](docs/storage.md)
- [Åtkomst och tjänstekontrakt](docs/access.md)
- [CI, månadsgranskning och manuell reservgranskning](docs/ci.md)

Validering och secretskanning körs på GitHub-hostade `ubuntu-latest`, även för
fork-PR:er, utan installationshemligheter eller åtkomst till hemnets Home Assistant.
Den månatliga granskningen är ett externt kontrakt i det privata repot
`agrolsy-org/wp-plugin-ci`. Aktuell körning, runner och rapport måste verifieras där;
det här repot intygar inte live-status.

Lokal reservkörning:

```bash
python -m compileall -q custom_components
python -m pytest -q
```

Hassfest och HACS kör containerbaserade actions i CI. Om dessa inte har körts ska
den manuella leveransavstämningen säga det uttryckligen.

Version 0.7.3 hanterar underhåll som registreras i efterhand med utförandetid och
historisk mätarställning från Recorder.

Version 0.7.2 hanterar administratörsbehörighet för användarinitierade anrop till
integrationens skrivande tjänster. Interna Home Assistant-automationer utan
användarkontext fortsätter fungera.

Version 0.7.0 hanterar bland annat:

- egen beständig total för vattenförbrukning
- separata vattenfilter kol och bomull med egen byteshistorik
- diff mellan efterföljande mätarställningar i underhållshistoriken
- dynamiska underhållsobjekt som kan skapas direkt från dashboarden
- tidsintervall i dagar, veckor, månader och år
- mätarbaserade intervall mot valfri numerisk Home Assistant-sensor
- Mammotion Luba-blad med bytesintervall som synkas live från Mammotions egen slitagevarning
- underhållshistorik med möjlighet att ta bort och ångra felaktiga poster
- generella problem-entiteter och kvitteringsknappar per serviceobjekt
- flera samtidiga externa varningsvillkor per objekt
- beständiga notiser och återkommande `blomster_maintenance_reminder`-event

## Dynamiska underhållsobjekt

Kortet `custom:blomster-maintenance-manager-card` visar befintliga underhållsobjekt och låter dig skapa nya utan kod- eller YAML-ändringar. Ange namn, intervall och om intervallet ska baseras på tid eller på en mätare/sensor.

För tid kan du välja dagar, veckor, månader eller år. Månader och år räknas kalenderbaserat. För mätarbaserade intervall väljs en numerisk Home Assistant-sensor och dess enhet används automatiskt.

Nya objekt får automatiskt en underhållssensor, problemsensor och kvitteringsknapp. Managerkortet visar en knapp för att registrera utfört underhåll, och historikkortet hittar objekten automatiskt.

## Vattenförbrukning

Grohe-entiteten som ska användas är dagsförbrukningen:

```text
sensor.garage_vattenmatare_water_consumption
```

Den återställs dagligen. Integrationen sparar därför en egen total och lägger till förändringen i dagsvärdet. Ett lägre värde tolkas som att en ny dag har börjat.

Mätaren installerades den 6 juli 2026, men Home Assistant saknar hela historiken. Grohe-appen visade därför den korrekta baslinjen:

```text
14 839 L
```

Efter installation kan tjänsten `blomster_maintenance.set_water_baseline` köras med `14839`, men bara om ingen baslinje redan finns. Tjänsten sparar samtidigt Grohes aktuella dagsvärde så att dagens förbrukning inte dubbelräknas.

Varning: tjänsten skriver alltid över den sparade totalen och rensar importflaggan, även om setup redan har etablerat en aktuell total från Recorder. Kontrollera därför först att `sensor.ackumulerad_vattenforbrukning` är otillgänglig (baslinje saknas). Om sensorn redan visar ett värde, jämför det med Grohe-appens aktuella total innan du kör tjänsten. Repositoryt kan inte verifiera att 14839 fortfarande är rätt vid körningstillfället.

Om Recorder har historik från installationsdatum till nutid försöker
integrationen i stället bygga baslinjen automatiskt. Kontrollen gäller endast
ändpunktstäckning: första provet måste ligga högst 6 timmar efter installationsdatum,
sista provet högst 6 timmar före nu, och minst två prover krävs. Interna luckor
mellan dessa prover kontrolleras inte, så en importerad total kan underskatta
förbrukningen om Recorder saknar data mitt i perioden. Jämför den importerade totalen
med Grohe-appen och sätt vid behov baslinjen manuellt. Historik som saknar början
eller slut avvisas. Fram tills en säker Recorder-import eller manuell baslinje
finns är totalsensorn otillgänglig i stället för att visa ett falskt `0 L`.

Integrationen skapar:

```text
sensor.ackumulerad_vattenforbrukning
```

## Mammotion Luba-blad

Följande entiteter används:

```text
sensor.garden_hugo_ii_luba_vpqnssl9_bladanvandningstid
sensor.garden_hugo_ii_luba_vpqnssl9_bladslitagevarningstid
```

`bladslitagevarningstid` är Mammotions egen tröskel för byte, i timmar (kan skilja sig från fabriksstandarden och skiftas om Mammotion ändrar den). Integrationen läser detta värde live och skapar:

```text
sensor.luba_blad_aterstaende_tid
binary_sensor.luba_blad_behover_bytas
```

`sensor.luba_blad_aterstaende_tid` = `bladslitagevarningstid − bladanvandningstid` (aldrig under 0). Om varningsentiteten är otillgänglig faller integrationen tillbaka på det konfigurerade bytesintervallet (`blade_interval_hours`, standard 150 timmar) tills den är tillgänglig igen.

Varningen (`binary_sensor.luba_blad_behover_bytas`) blir aktiv när användningstiden når samma effektiva tröskel.

## Generella varningar och kvittering

`configure_item` accepterar `warning_entities`, en lista med externa villkor
som kombineras med objektets intervall. Varje objekt får en problemsensor och
en kvitteringsknapp. En kvittering gäller bara exakt den aktuella kombinationen
av orsaker; när status eller en extern varning förändras aktiveras problemet på
nytt. Aktiva problem skapar en beständig notis och ett återkommande event som
kan användas som trigger för valfri mobil push-automation.

Integrationsinställningarna kan ändras via Home Assistants Options-dialog utan
att integrationen behöver tas bort och läggas till igen.

## Underhållshistorik

Tjänsten `blomster_maintenance.record_maintenance` sparar datum, anteckning och vald mätarställning. Varje historikpost får ett stabilt unikt ID. Datan lagras lokalt med Home Assistants Store-API under `.storage` och följer med vanliga Home Assistant-backuper.

Exempel för kolfilter:

```yaml
action: blomster_maintenance.record_maintenance
data:
  item_id: water_filter
  name: Vattenfilter kol
  meter_entity: sensor.ackumulerad_vattenforbrukning
  note: Nytt filter monterat.
```

Det anpassade Lovelace-kortet visar datum, mätarvärde och diff mot föregående registrering för samma objekt. Första registreringen visar `–` som diff eftersom tidigare mätarvärde saknas.

Administratörer kan skicka en valfri `performed_at` med en tidigare ISO 8601-tid med tidszon, till exempel `"2025-06-15T12:15:00+02:00"`. Om en mätare används sparas dess senaste Recorder-tillstånd vid eller före tiden. Om det saknas eller inte är ett giltigt mätvärde avvisas registreringen.

Kortet visar också en **Ta bort**-knapp på varje rad. Borttagningen kräver bekräftelse, sker i integrationens backend och uppdaterar historik samt berörda sensorer direkt.

Samma funktion kan användas manuellt:

```yaml
action: blomster_maintenance.delete_maintenance
data:
  item_id: water_filter
  event_id: ID_FRÅN_HISTORIKEN
```

Tjänsten för registrering returnerar `item_id` och `event_id` när den anropas med tjänstesvar. Det gör att en automation eller annan klient kan erbjuda **Ångra** och ta bort exakt den nyss skapade posten.

Äldre poster utan ID migreras automatiskt nästa gång integrationen laddas.

## Installation via HACS

1. Öppna HACS.
2. Gå till Integrations.
3. Öppna menyn och välj Custom repositories.
4. Lägg till:

   ```text
   https://github.com/agrolsy-org/blomster-underhall
   ```

5. Välj kategorin Integration.
6. Installera Blomster Underhåll.
7. Starta om Home Assistant.
8. Gå till Inställningar → Enheter och tjänster → Lägg till integration.
9. Sök efter Blomster Underhåll.

Vid konfiguration används:

```text
Grohe dagsförbrukning:
sensor.garage_vattenmatare_water_consumption

Installationsdatum:
2026-07-06

Bladanvändningstid:
sensor.garden_hugo_ii_luba_vpqnssl9_bladanvandningstid

Bladslitagevarning:
sensor.garden_hugo_ii_luba_vpqnssl9_bladslitagevarningstid

Bytesintervall:
150 timmar
```

## Manuell installation

Kopiera katalogen:

```text
custom_components/blomster_maintenance
```

till:

```text
/config/custom_components/blomster_maintenance
```

Starta sedan om Home Assistant och lägg till integrationen från gränssnittet.
