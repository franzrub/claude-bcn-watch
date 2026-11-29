# claude-bcn-watch

Ogni giorno legge alcune pagine pubbliche e apre una issue (che arriva per mail) per ogni evento AI/tech nuovo a Barcellona nei prossimi 60 giorni.

Fonti (in `SOURCES` dentro `check.py`):

- Luma: Claude Community (feed calendario completo, solo Barcellona), luma.com/barcelona (solo AI/tech), Barcelona Techies, Tech Spirit, AI Summit Barcelona
- Meetup: AI Engineers Barcelona, BUZOKU, BarcelonaJS, Techies Barcelona, Barcelona Digital Nomads (solo AI/tech)

Gli appuntamenti ricorrenti (stesso titolo) si segnalano una volta sola. Esclusi gli eventi online e quelli riservati alle donne.
Il log di ogni giro dice quanti eventi ha letto ogni fonte; se una fonte cambia struttura il giro fallisce e arriva la mail di GitHub.
