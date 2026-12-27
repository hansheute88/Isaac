# Isaac Visual Watchdog für isaac-free

Der Render-Build in diesem Branch startet den lokalen Beobachter neben dem Kernel. Der Beobachter prüft /healthz, öffnet das Dashboard über Loopback in Chromium und untersucht das Bildschirmbild mit Tesseract. Er schreibt feste Signalnamen in die Logs und entfernt das temporäre Browserprofil und die Aufnahme. Nach jedem Durchlauf wartet er 3600 Sekunden (eine Stunde); das Intervall lässt sich über `ISAAC_WATCH_INTERVAL_S` setzen (Grenzen 30 bis 86400 Sekunden). Der Intervall läuft nur während der aktiven Laufzeit des Containers. Grund für den langen Abstand: Jeder Dashboard-Aufruf erzeugt WebSocket-Antworten und zählt auf Render gegen das kostenlose Monatskontingent von 5 GB.

## Testen

Im Verzeichnis scripts/isaac_watch mit Python 3 und Tesseract (englische Sprachdaten):

    python3 -m unittest -v
    python3 watch.py /pfad/zur/aufnahme.png
    python3 verify.py /pfad/zu/den/vier/referenzbildern

result.json enthält die anonymisierten Klassifikationen der vier Referenzaufnahmen. Die Zuordnung in Eingabereihenfolge steht in verify.py. Zwei Ansichten zeigen denselben fehlgeschlagenen Task. Die drei Timeout-Zeilen der vierten Aufnahme gehören zum sichtbaren Verlauf. Gemeinsames Auftreten eines Qualitätsurteils und interner Kontextmarker erfordert eine Prüfung der Task-ID. Die vier Referenzen stammen aus der Regelentwicklung. Die Genauigkeit auf unabhängigen Bildern ist offen.

## Speicher und Wiederherstellung

Budget für isaac-free: 0 €. Neun API-Antworten wurden am 15. Dezember 2026 außerhalb von Render archiviert und per SHA-256 geprüft. Sie enthalten einen Teil des Zustands. Eine vollständige Sicherung der Produktionsdatenbank und der separaten Laufzeitdateien ist offen. Der lokale Speicher von Render Free ist flüchtig, auch beim Einschlafen des Dienstes. [Render Free](https://render.com/docs/free)

Bei bereits bestehendem, autorisiertem Dateizugriff auf die laufende SQLite-Datenbank:

    python3 sqlite_snapshot.py /pfad/zur/isaac.db /geschuetztes-ziel/isaac-snapshot.db

Das Werkzeug nutzt die SQLite-Backup-API und prüft die Kopie mit integrity_check. Das Ziel muss neu sein und auf einem Dateisystem liegen, das Hardlinks unterstützt. Anschließend die Kopie außerhalb des Containers gesichert aufbewahren. Vor der Umschaltung Schreibzugriffe anhalten, alle weiteren veränderlichen Speicherorte anhand der laufenden Konfiguration inventarisieren, Audit-Dateien und Arbeitsdateien konsistent mit sichern und die Wiederherstellung isoliert prüfen. Beim Abgleich Tabellen, Anzahlen, letzte erwartete Einträge sowie Dateiprüfsummen kontrollieren. Neue Schreibzugriffe erst nach dem verifizierten Restaurieren freigeben. Dieses Werkzeug benötigt Zugriff auf die Quelle vor dem ersten Redeploy.

Für zukünftige verlustarme Persistenz müssen bestätigte Schreibvorgänge auf dauerhaftem Speicher landen. Zusätzlich unabhängige versionierte Backups und Wiederherstellungstests vorsehen. Der externe Speicher im Gratis-Kontingent und seine Integration sind offen.

## Einsatzgrenzen

Der Free-Container muss Chromium, OCR und Kernel gemeinsam tragen. Vor dem produktiven Einsatz Build, erste echte Dashboard-Aufnahme, Speicherverbrauch und zweiten Durchlauf prüfen. Die lokale Testumgebung konnte den Healthcheck ausführen, enthielt aber nur den Chromium-Starter ohne Browser-Binärdatei. Chromium verwendet hier --no-sandbox unter einem unprivilegierten Benutzer. Dashboard-Inhalte und mögliche Browserressourcen beim Deployment entsprechend beurteilen. Ein OCR-Befund allein autorisiert keine Aktion.

## Roboflow

Isaac Vision Lab wurde als privates Objekterkennungsprojekt eingerichtet. Der separate Workflow verwendet RF-DETR Nano, Schwelle 0,5 und deaktiviertes Active Learning. Er liefert Vorhersagen und ein markiertes Bild. Die Workflowdefinition wurde validiert. Die vier Dashboard-Referenzen wurden lokal mit OCR verarbeitet. Die hiesige Watchdog-Laufzeit benötigt keinen Roboflow-Schlüssel.
