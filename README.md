# Horitzó

**Horitzó** és una aplicació web per a persones amb esclerosi múltiple (EM) dissenyada per al seguiment diari de símptomes, la predicció explicable del benestar i el control de costos ocults i ajuts econòmics.

> **Avís:** Aquesta eina és informativa i de suport a l'autogestió. No diagnostica ni substitueix les decisions del vostre equip mèdic.

## Funcionalitats principals

- **Registre diari (< 30 s):** Valoració ràpida del benestar, fatiga, hores de son, estrès i minuts d'exercici.
- **Predicció personalitzada de demà:** Model bayesià en línia que combina el registre diari amb la previsió meteorològica local (Open-Meteo), mostra un cinturó visual dels factors que pugen o baixen el benestar, envia avisos meteorològics (calor, canvis bruscos de temperatura, humitat i pressió) i proposa un consell accionable per a aquesta nit.
- **Seguretat clínica:** Avís vermell automàtic en detectar 3 o més dies seguits de benestar baix, informe resum en PDF per a la consulta i agenda de l'equip de salut (`Professionals`).
- **Costos ocults i ajuts econòmics:** Registre de despeses associades a l'EM i seguiment dels temps d'espera de sol·licituds d'ajuts.
- **Privacitat local:** Base de dades SQLite xifrada amb AES (`cryptography.fernet`) a disc i desxifrada només en memòria.

## Execució en local

```bash
uv sync
uv run streamlit run app.py
```

## Proves

```bash
uv run pytest
```
