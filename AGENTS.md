# Instruktioner för AI-agenter

Blomster Underhåll: en egen Home Assistant-integration för husets underhåll, servicehistorik och mätarbaserade påminnelser.

Läs README.md för detaljer.

## Arbetssätt

- **Ärende först:** allt som Elsa beställer dokumenteras först i ett GitHub-ärende (beställning med hennes ord, beslut som tagits, vad som är klart, vad som återstår, beslut som bara Elsa tar, risker). Sök först efter befintligt ärende och i repots historik, och fråga Elsa bara om beslut som är hennes. Därefter startas agenter, med ärendenumret i uppdraget. Varje PR länkar ärendet med `Refs` (inte `Closes`) och beskriver vad som är provat, inte provat, risker och vad som krävs före utrullning.
