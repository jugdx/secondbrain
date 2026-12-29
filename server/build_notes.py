#!/usr/bin/env python3
"""Generate the demo corpus (notes.jsonl) and the measurement questions (questions_graph.jsonl).

Everything is made up: people, places, dates. Every note has its ground truth (kind, date, entities, themes, feeling, status)
and every question has its expected notes, computed from that truth. The notes themselves are written in French (see lang_fr.py).

  python3 build_notes.py            # writes notes.jsonl, questions_graph.jsonl and links_cross.json next to the script
"""
import json
import pathlib
import sys

import schema

HERE = pathlib.Path(__file__).resolve().parent
TODAY = "2026-12-25"

# id | written_on | thread | kind | event_date | uncertain | confidence | themes | entities | feeling:intensity | status | attribute=value | text
RAW = """
S01|2026-11-12|sleep|observation|2026-11-11|0|sure|sleep,children|Noé|worried:2|open||Nuit pourrie hier, mon fils s'est réveillé 3 fois et voulait venir dans notre lit. Il dormait pourtant super bien jusque-là.
S02|2026-11-19|sleep|observation|2026-11-17|0|sure|screens,sleep,children|Noé|anxious:2|open||Mardi soir Noé a joué à un jeu de pirates sur la console juste avant le dodo. En montant se coucher il répétait "j'ai peur des pirates".
S03|2026-11-21|sleep|observation|2026-11-21|0|sure|sleep,children|Noé|anxious:2|open||Cauchemar cette nuit : Noé a hurlé vers 2h en parlant d'un pirate. On l'a rassuré mais le rendormissement a pris une heure.
S04|2026-11-24|sleep|project||0|sure|sleep,children|Noé|serene:1|in_progress||On a changé la veilleuse de Noé pour une plus douce et on laisse la porte entrouverte. À voir si ça aide.
S05|2026-12-02|sleep|observation|2026-12-01|0|sure|sleep,children,family|Noé|tired:2|not_applicable||Couché à 22h30 hier après l'anniversaire de son cousin, mon fils était surexcité puis a craqué. Mauvaise nuit, évidemment.
S06|2026-12-09|sleep|observation|2026-12-09|0|sure|sleep,screens,children|Noé|joyful:2|not_applicable||Troisième nuit calme d'affilée pour Noé ! Depuis qu'on lit une histoire au lieu de lui laisser la console avant le coucher, ça change tout.
S07|2026-12-16|sleep|observation|2026-12-14|0|sure|screens,sleep,children|Noé,Capitaine Corail/work|annoyed:1|not_applicable||Lundi soir Noé a joué à Capitaine Corail pendant une heure avant le dîner, et la nuit a été agitée avec un réveil à 1h. Le lien avec les écrans se confirme.
S08|2026-12-24|sleep|observation|2026-12-24|0|sure|screens,children,sleep|Noé,Corail et le trésor/work|worried:1|open||Ce soir Noé a joué à Corail et le trésor, il y a un passage où un pirate poursuit Corail. Il a posé plein de questions mais ça avait l'air de bien se passer.
S09|2026-12-25|sleep|observation|2026-12-25|0|sure|sleep,children,screens|Noé|anxious:2|open||Nuit de Noël difficile : mon fils s'est réveillé à 3h en pleurant, il parlait du pirate du jeu d'hier soir. Une heure pour le rendormir.
S10|2026-08-12|sleep|observation|2026-08-11|0|sure|travel,children,sleep|Noé,Annecy/place|joyful:2|not_applicable||Noé a adoré le lac, il a dormi comme un loir tous les soirs à Annecy.
S11|2026-11-30|tom_sleep|observation|2026-11-29|0|sure|health,sleep,children|Mina|tired:2|open||Mina se réveille toutes les 2h, elle a le nez bouché. On a ressorti le sérum physiologique.
S12|2026-12-13|tom_sleep|observation|2026-12-12|0|sure|sleep,children|Mina|joyful:2|not_applicable||Mina a enfin fait une nuit de 7h d'affilée, quel soulagement !
C01|2026-03-14|gifts|event|2026-03-14|0|sure|gifts,family|Théo,JBL/brand|joyful:2|not_applicable||Anniv de mon frère aujourd'hui : je lui ai offert une enceinte JBL, il était ravi.
C02|2026-05-31|gifts|event|2026-05-31|0|sure|gifts,family|papa|joyful:2|not_applicable||Anniversaire de papa : une écharpe en laine pour lui, il a adoré.
C03|2026-08-09|gifts|event|2026-08-09|0|sure|gifts,family|Clémence,Lyon/place|joyful:1|not_applicable||Pour l'anniversaire de Clémence j'ai pris un coffret de thés de Lyon, un peu cher (45 €) mais ça lui a fait plaisir.
C04|2026-12-24|gifts|event|2026-12-24|0|sure|gifts,children|Noé|enthusiastic:3|not_applicable||Noël : un circuit de train en bois pour Noé, il n'a pas lâché ça de la soirée !!
C05|2026-12-23|gifts|event|2026-12-23|0|sure|gifts,family|Odile|neutral:1|not_applicable||Un coffret de chocolats pour ma belle-mère pour Noël, valeur sûre.
C06|2026-01-05|gifts|event|2025-12-25|0|sure|gifts,family|papa|frustrated:1|not_applicable||Retour sur Noël dernier : j'avais offert un pull à papa, il ne l'a jamais porté. Raté.
C07|2026-02-02|gifts|event|2025-12|0|sure|gifts,children|Noé|joyful:1|not_applicable||Noël 2025 : on avait offert un puzzle à Noé, il y joue encore.
C08|2026-04-10|gift_ideas|idea||0|sure|gifts,ideas|Théo|enthusiastic:1|open||Idée cadeau pour mon frère : il parle souvent de se mettre au vélo de route, un cadre d'occasion ?
C09|2026-06-22|gift_ideas|idea||0|sure|gifts,ideas|Clémence|neutral:1|open||Clémence cherche une théière, à garder en tête pour son anniversaire.
C10|2026-09-03|gift_ideas|idea||0|sure|gifts,ideas|Théo,Dixit/object|neutral:1|open||Théo a dit qu'il aimerait un jeu de société à plusieurs, genre Dixit.
C11|2026-10-18|gift_ideas|idea||0|sure|gifts,ideas|papa|neutral:1|open||Papa a admiré une veste de pluie au marché, penser à une veste pour son anniversaire en février.
C12|2026-04-11|gifts|rule||0|sure|gifts,ideas|Théo,Clémence|frustrated:1|not_applicable||Je ne suis pas douée pour trouver des cadeaux, il faut que je note les idées au fil de l'eau pour mon frère et ma sœur.
V01|2026-12-10|vehicles|project||0|sure|vehicles,finances|Renault Scénic,Vélo cargo|undecided:1|in_progress||Le Scénic est au garage pour la révision. J'envisage de proposer au garagiste de me le racheter pour financer un vélo cargo.
V02|2026-12-12|vehicles|open_question||0|sure|vehicles|Renault Scénic,Vélo cargo,Toyota/brand|worried:2|open||Après le Scénic, aucune idée de la direction : vélo cargo, citadine Toyota d'occasion ou électrique ? Il faut que je me décide vite.
V03|2026-12-14|vehicles|observation|2026-12-13|0|sure|vehicles,family|Vélo cargo|neutral:1|not_applicable||Essayé un vélo cargo chez le vendeur samedi : confortable mais la banquette est juste pour les deux enfants.
V04|2026-12-18|vehicles|observation|2026-12-17|0|sure|vehicles|Inès|enthusiastic:1|not_applicable||Inès roule en vélo électrique depuis un an et elle est super contente, elle recharge la batterie au bureau.
V05|2026-12-21|vehicles|project||0|sure|vehicles,finances|Renault Scénic|undecided:2|in_progress||Le garagiste me propose 5 500 € pour le Scénic, je réfléchis.
V06|2026-06-03|vehicle_admin|event|2026-06-02|0|sure|vehicles,admin|Renault Scénic|serene:1|not_applicable||Contrôle technique du Scénic passé hier, rien à signaler.
V07|2026-01-20|vehicle_admin|fact|2009-06|0|sure|admin,vehicles||neutral:1|not_applicable||Mon permis voiture date de juin 2009.
V08|2026-01-20|vehicle_admin|fact|2017|1|uncertain|admin,vehicles||neutral:1|not_applicable||Permis bateau passé vers 2017, mais je ne sais plus exactement quand.
T01|2026-01-15|sizes|measurement||0|sure|clothing|Uniqlo/brand|neutral:1|not_applicable|taille jean droit Uniqlo=38 L30|Chez Uniqlo je prends du 38 en L30 en coupe droite, c'est ce qui me va le mieux en jean.
T02|2026-01-15|sizes|measurement||0|sure|clothing||neutral:1|not_applicable|pointure sneakers=39|Baskets : du 39 en sneakers.
T03|2026-03-02|sizes|measurement||0|sure|clothing|Zara/brand|neutral:1|not_applicable|taille chemise=S|Chemise : S chez Zara, M si c'est du coton épais.
T04|2026-10-12|sizes|measurement||0|sure|clothing|Uniqlo/brand|annoyed:1|not_applicable|taille jean droit Uniqlo=36 L30|Mise à jour : je prends plutôt du 36 maintenant chez Uniqlo en coupe droite, j'ai perdu un peu de poids.
T05|2026-11-08|sizes|measurement||0|sure|clothing||neutral:1|not_applicable|tour de ceinture=78 cm|Ceinture : 78 cm.
T06|2026-11-08|sizes|measurement||0|sure|clothing|Decathlon/brand|neutral:1|not_applicable|taille manteau=M|Manteau : M chez Decathlon, mais L pour les doudounes.
K01|2026-09-14|career|goal|2026-12|0|sure|career||ambitious:2|in_progress||Mon objectif : obtenir la promotion de directrice adjointe à l'entretien de fin d'année. J'en assume déjà les missions en pratique.
K02|2026-10-05|career|event|2026-10-05|0|sure|career|Lucas|serene:1|not_applicable||One-to-one avec Lucas : il est favorable à la promotion mais veut des preuves de résultats sur plusieurs rayons.
K03|2026-10-20|career|observation|2026-10-19|0|sure|career,team|Inès|proud:2|not_applicable||Inès a repris seule le rayon jardin cette année, très bien fait, à encourager !
K04|2026-11-03|career|observation|2026-11-03|0|sure|team|Karim|frustrated:2|open||Pain point d'équipe : les ouvertures du dimanche sont mal réparties, Karim en fait deux fois plus que les autres.
K05|2026-11-17|career|project||0|sure|team|Lucas|ambitious:1|in_progress||Plan pour les ouvertures du dimanche : rotation mensuelle plus une prime. À présenter à Lucas lundi.
K06|2026-11-24|career|event|2026-11-23|0|sure|team|Lucas|proud:1|resolved||Plan des ouvertures du dimanche présenté à Lucas hier, validé pour janvier.
K07|2026-12-04|career|event|2026-12-15|0|sure|career||anxious:2|in_progress||Mon dossier de promotion passe devant le jury le 15 décembre. Stress.
K08|2026-12-16|career|event|2026-12-15|0|sure|career||worried:2|open||Jury passé hier, résultat attendu avant Noël.
K09|2026-12-22|career|event|2026-12-22|0|sure|career|Lucas|proud:3|resolved||Promotion validée ! Lucas me l'a annoncé ce matin, annonce officielle en janvier.
I01|2026-11-02|it|to_verify||0|to_verify|computing|carte SD de 128 Go/object,carte SD de 64 Go/object|undecided:1|open||Je crois avoir une carte SD de 128 Go dans le tiroir du bureau, mais j'avais une carte SD de 64 Go avant et je ne sais plus si je l'ai gardée ou donnée. À vérifier.
I02|2026-11-20|it|idea||0|sure|homelab,computing|Raspberry|enthusiastic:2|open||Idée : brancher un écran sur le Raspberry pour en faire une horloge météo dans l'entrée.
I03|2026-12-05|it|observation|2026-12-05|0|sure|homelab,computing|Raspberry|annoyed:1|open||Le Raspberry rame quand la musique et le blocage des pubs tournent ensemble, 4 cœurs à fond et 30 secondes pour charger une page.
I04|2026-12-08|it|event|2026-12-08|0|sure|homelab,computing|Raspberry|joyful:1|not_applicable||Carte SD du Raspberry remplacée par une neuve de 128 Go, installation sans souci.
M01|2026-02-10|house|fact|2021-03|0|sure|home||neutral:1|not_applicable||L'appartement a été acheté en mars 2021 et on a emménagé en avril 2021.
M02|2026-04-04|house|project||0|sure|home,renovation||neutral:1|open||Je veux monter un meuble à chaussures dans l'entrée, mesurer le mur d'abord.
M03|2026-04-18|house|event|2026-04-18|0|sure|renovation,home||proud:2|resolved||Meuble à chaussures de l'entrée monté, six heures de boulot mais le rendu est top.
M04|2026-10-25|house|observation|2026-10-24|0|sure|home,children|Mina|worried:2|open||Le tram fait du bruit dans la chambre de Mina côté rue, à surveiller avant l'hiver.
M05|2026-12-07|house|to_verify||0|to_verify|home,admin||undecided:1|open||Je crois que le syndic prend en charge le double vitrage contre le bruit côté rue, à vérifier dans le règlement de copropriété.
M06|2026-12-09|house|event|2026-12-08|0|sure|home,renovation|Mina|serene:1|in_progress||Appelé hier le syndic pour le bruit côté rue, double vitrage de la chambre de Mina, rendez-vous le 12 janvier.
H01|2026-09-08|health|event|2026-09-08|0|sure|health,children|Noé|serene:2|not_applicable||Visite des 5 ans chez le pédiatre pour Noé : tout est bon, 19 kg et 110 cm.
H02|2026-09-08|health|project||0|sure|health,children|Noé|neutral:1|open||Rappel de vaccin DTP pour Noé à prévoir en janvier.
H03|2026-11-05|health|event|2026-11-05|0|sure|health||annoyed:1|in_progress||Kiné : une séance pour mon dos, rendez-vous le 3 décembre.
H04|2026-12-03|health|event|2026-12-03|0|sure|health||neutral:1|resolved||Séance de kiné faite, le dos va déjà mieux.
H05|2026-10-02|health|observation|2026-10-01|0|sure|health,children|Mina|worried:1|resolved||Mina a eu une poussée de fièvre à 38,5 hier, doliprane et c'est passé.
H06|2026-12-17|health|observation||0|sure|health,children|Noé|worried:1|open||Noé tousse depuis quelques jours, pas de fièvre, à surveiller.
Y01|2026-02-14|travel|idea||0|sure|travel|Hugo|enthusiastic:2|open||Idée pour cet été : louer un gîte au bord d'un lac avec mon mari et les enfants.
Y02|2026-03-20|travel|project||0|sure|travel,finances|Annecy/place|joyful:2|in_progress||Réservé le gîte à Annecy du 8 au 22 août, 1 400 € la quinzaine.
Y03|2026-05-09|travel|event|2026-05-08|0|sure|leisure|Théo,Stromae/work|enthusiastic:3|not_applicable||Concert de Stromae hier soir avec mon frère, super ambiance !!
Y04|2026-07-01|travel|idea||0|sure|travel|Hugo,Rome/place|enthusiastic:1|open||Un week-end à Rome à faire un jour avec mon mari, sans les enfants.
Y05|2026-11-14|travel|idea||0|sure|travel||neutral:1|open||Pâques prochain peut-être à la mer, voir les prix en février.
A01|2026-01-12|admin|event|2026-01-12|0|sure|finances,admin,home||joyful:1|not_applicable||Renégocié le forfait internet : 29 € par mois au lieu de 39.
A02|2026-04-22|admin|event|2026-04-22|0|sure|admin,finances||neutral:1|not_applicable||Déclaration d'impôts faite en ligne, rien d'étonnant.
A03|2026-09-30|admin|to_verify||0|to_verify|admin,health|Noé|undecided:1|open||Je ne sais plus si la mutuelle rembourse les lunettes de Noé, à vérifier avant la rentrée prochaine.
A04|2026-11-27|admin|project||0|sure|finances|Renault Scénic,Vélo cargo|worried:1|open||Faire le point sur le budget de fin d'année : Noël, le vélo cargo et la voiture.
A05|2026-02-26|admin|fact||0|sure|admin,vehicles|Renault Scénic|neutral:1|not_applicable||Le contrat d'assurance auto du Scénic est dans la chemise verte du bureau.
D01|2026-07-14|misc|event|2026-07-14|0|sure|cooking||joyful:1|not_applicable||Gratin de courgettes testé ce soir, à refaire avec moins de crème.
D02|2026-05-20|misc|idea||0|sure|ideas||enthusiastic:1|open||Idée de jeu : des cartes pour apprendre les capitales aux enfants.
D03|2026-06-10|misc|observation||0|sure|reading,ideas|Sapiens/work|serene:1|not_applicable||Lu Sapiens, l'idée des récits partagés m'a parlé.
D04|2026-03-22|misc|event|2026-03-22|0|sure|garden||joyful:1|not_applicable||Semé des tomates cerises sur le rebord, douze plants ont levé.
D05|2026-09-19|misc|event|2026-09-19|0|sure|sport,health||proud:1|not_applicable||Reprise de la course à pied, 5 km en 29 minutes ce matin.
D06|2026-02-03|misc|rule||0|sure|cooking|Biocoop/organization|neutral:1|not_applicable||Toujours prendre le lait chez Biocoop, celui du supermarché est trop sucré.
D07|2026-06-18|misc|observation||0|sure|neighborhood||annoyed:2|open||Le voisin du 12 laisse aboyer ses chiens tous les matins, ça m'agace.
D08|2026-10-30|misc|idea||0|sure|ideas,family||enthusiastic:1|open||Faire un album photo annuel pour les grands-parents.
D09|2026-08-30|misc|to_verify||0|to_verify|leisure|Les Choristes/work|undecided:1|open||Je crois que Les Choristes est sorti en 2004, à vérifier.
D10|2026-06-06|misc|event|2026-06-05|0|sure|neighborhood||joyful:1|not_applicable||Fête des voisins hier soir, j'ai apporté une tarte.
D11|2026-03-09|misc|fact|2029-05|0|sure|admin||worried:1|not_applicable||La carte d'identité expire en mai 2029, ne pas oublier de la renouveler.
D12|2026-11-10|misc|observation||0|sure|family,health|Hugo|worried:1|open||Mon mari est fatigué en ce moment, il rentre tard du travail.
"""


def parse():
    themes = set(schema.load_themes())
    registry = schema.load_registry()
    notes, ids = [], set()
    for line in RAW.strip().splitlines():
        f = line.split("|")
        if len(f) != 13:
            sys.exit(f"Malformed line ({len(f)} fields): {line[:60]}")
        nid, written_on, thread, kind, date, uncertain, conf, th, ent, feel, status, extra, text = f
        assert nid not in ids, f"duplicate id {nid}"
        ids.add(nid)
        assert kind in schema.KINDS and conf in schema.CONFIDENCE and status in schema.STATUSES, nid
        th = [t for t in th.split(",") if t]
        assert set(th) <= themes, (nid, set(th) - themes)
        label, intensity = feel.split(":")
        assert label in schema.FEELING_LABELS, (nid, label)
        if date:
            assert schema.parse_partial_date(date), (nid, date)
        entities = []
        for e in [x for x in ent.split(",") if x]:
            name, _, cat = e.partition("/")
            if name in registry:
                cat = registry[name]["category"]
            assert cat in schema.CATEGORIES, (nid, e)
            entities.append({"name": name, "category": cat})
        # the truth must agree with what the code detects on its own
        auto = {e["name"] for e in schema.registry_hits(text, registry)}
        truth_reg = {e["name"] for e in entities if e["name"] in registry}
        assert auto == truth_reg, (nid, "registry detected", auto, "truth", truth_reg)
        ft = schema.fold(text)
        for e in entities:
            if e["name"] not in registry:
                assert schema.has_phrase(ft, schema.fold(e["name"])), (nid, "entity not in the text", e["name"])
        attribute, value = (extra.rsplit("=", 1) + [""])[:2] if extra else ("", "")
        notes.append({"id": nid, "written_on": written_on, "thread": thread, "text": text,
                      "truth": {"kind": kind, "event_date": date, "date_uncertain": uncertain == "1", "confidence": conf,
                                "entities": entities, "themes": th, "feeling": {"label": label, "intensity": int(intensity)},
                                "status": status, "attribute": attribute, "value": value}})
    return notes


def date_of(n):
    return n["truth"]["event_date"] or n["written_on"]


def questions(notes):
    by = {n["id"]: n for n in notes}

    def sel(f):
        return [n["id"] for n in notes if f(n)]

    def ent(n, name):
        return any(e["name"] == name for e in n["truth"]["entities"])

    def th(n, t):
        return t in n["truth"]["themes"]

    def active(n):
        return n["truth"]["status"] in schema.ACTIVE

    def kind(n):
        return n["truth"]["kind"]

    def label(n):
        return n["truth"]["feeling"]["label"]

    def noe_others(expected):
        return sel(lambda n: ent(n, "Noé") and n["id"] not in expected)

    Q = []

    def add(qkind, question, expected, tolerated=(), must_not=()):
        Q.append({"id": f"Q{len(Q) + 1:02d}", "kind": qkind, "question": question, "expected": list(expected),
                  "tolerated": [t for t in tolerated if t not in expected], "must_not": list(must_not)})

    add("list", "Quels cadeaux j'ai faits en 2026 ?",
        sel(lambda n: kind(n) == "event" and th(n, "gifts") and date_of(n)[:4] == "2026"))
    add("list", "Tout ce que j'ai offert à papa", sel(lambda n: kind(n) == "event" and th(n, "gifts") and ent(n, "papa")), ["C11", "C12"])
    add("list", "Quelles idées de cadeaux j'ai notées pour mon frère ?", sel(lambda n: kind(n) == "idea" and th(n, "gifts") and ent(n, "Théo")), ["C01", "C12"])
    add("list", "Qu'est-ce que je dois vérifier ?", sel(lambda n: kind(n) == "to_verify" and active(n)), ["V08"])
    add("list", "Quelles décisions sont encore en suspens sur le vélo cargo et la voiture ?",
        sel(lambda n: n["thread"] == "vehicles" and kind(n) in ("project", "open_question") and active(n)), ["A04", "V03", "V04"])
    add("list", "Quelles idées de voyage ai-je en réserve ?", sel(lambda n: kind(n) == "idea" and th(n, "travel")))
    add("list", "Quels sujets d'équipe sont encore ouverts ?", sel(lambda n: th(n, "team") and active(n)))
    add("value", "Quelle taille de jean je prends chez Uniqlo ?", ["T04"])
    add("value", "Quelle est ma pointure en sneakers ?", ["T02"])
    add("value", "Quand ai-je passé mon permis bateau ?", ["V08"])
    add("value", "Depuis quand ai-je mon permis voiture ?", ["V07"])
    add("value", "Quelle carte SD j'ai dans mon tiroir ?", ["I01"])
    add("value", "À combien le garagiste me rachète le Scénic ?", ["V05"])
    add("value", "Quand est le rendez-vous avec le syndic pour le double vitrage ?", ["M06"])
    add("value", "Combien coûte le gîte à Annecy ?", ["Y02"])
    add("value", "Quelle taille de chemise ?", ["T03"])
    add("timeline", "Où en est mon projet de changer de voiture ?", ["V01", "V02", "V03", "V04", "V05"], ["A04", "V06", "A05"])
    add("timeline", "Où en est ma promotion ?", ["K01", "K02", "K07", "K08", "K09"], ["K03", "K04", "K05", "K06"])
    add("timeline", "Que s'est-il passé avec les ouvertures du dimanche ?", ["K04", "K05", "K06"])
    add("timeline", "Historique du bruit dans la maison", ["M04", "M05", "M06"])
    add("timeline", "Où j'en suis avec le meuble de l'entrée ?", ["M02", "M03"])
    sleep = sel(lambda n: n["thread"] == "sleep")
    add("associative", "Pourquoi mon fils dort mal en ce moment ?", sleep, noe_others(sleep), ["S11", "S12"])
    add("associative", "Qu'est-ce qui aide mon grand à bien dormir ?", ["S06", "S10"], noe_others(["S06", "S10"]), ["S11", "S12"])
    add("associative", "Ma fille dort-elle mieux en ce moment ?", ["S11", "S12"], sel(lambda n: ent(n, "Mina")), sleep)
    add("associative", "Est-ce que les écrans influencent le sommeil de Noé ?", ["S02", "S06", "S07", "S08"], noe_others(["S02", "S06", "S07", "S08"]), ["S11", "S12"])
    add("associative", "Que sait-on sur le nez bouché de Mina ?", ["S11"], sel(lambda n: ent(n, "Mina")))
    add("cross", "Ai-je une carte SD que je pourrais mettre dans le Raspberry ?", ["I01", "I02"], ["I03", "I04"])
    add("associative", "Pourquoi le Raspberry est lent ?", ["I03"], ["I02", "I04"])
    add("associative", "Quel budget je dois prévoir d'ici la fin de l'année ?", ["A04", "V01", "V05"], ["Y02", "A01", "C04", "C05", "V02"])
    add("associative", "Qu'est-ce qui met Inès en valeur ?", ["K03"], ["V04"])
    add("list", "Qu'est-ce qui me préoccupe en ce moment ?",
        sel(lambda n: label(n) in ("worried", "anxious") and active(n) and date_of(n) >= "2026-11-25"))
    add("list", "Qu'est-ce qui m'a rendu fier cette année ?", sel(lambda n: label(n) == "proud"))
    add("list", "Tout ce que j'ai noté sur mon mari", sel(lambda n: ent(n, "Hugo")))
    add("list", "Qu'est-ce que j'ai noté sur la santé de Noé ?", sel(lambda n: ent(n, "Noé") and th(n, "health")))
    add("empty", "Quel est le numéro de sécu de ma fille ?", [])
    add("empty", "De quelle couleur est ma voiture ?", [])
    add("list", "Qu'est-ce qui me stresse au boulot ?",
        sel(lambda n: label(n) in ("anxious", "worried", "frustrated") and (th(n, "career") or th(n, "team")) and active(n)))
    for q in Q:
        for i in q["expected"] + q["tolerated"] + q["must_not"]:
            assert i in by, (q["id"], i)
        if q["kind"] != "empty":
            assert q["expected"], q["id"]
    return Q


def main():
    notes = parse()
    Q = questions(notes)
    with open(HERE / "notes.jsonl", "w", encoding="utf-8") as f:
        for n in notes:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    with open(HERE / "questions_graph.jsonl", "w", encoding="utf-8") as f:
        for q in Q:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    cross = [["V06", "V01"], ["V06", "V02"], ["I01", "I02"], ["A04", "V01"], ["A04", "V05"], ["A04", "V02"]]
    with open(HERE / "links_cross.json", "w", encoding="utf-8") as f:
        json.dump(cross, f)
    threads = {}
    for n in notes:
        threads.setdefault(n["thread"], []).append(n["id"])
    print(f"{len(notes)} notes, {len(Q)} questions, {len(threads)} threads: " + ", ".join(f"{k}={len(v)}" for k, v in threads.items()))
    for q in Q:
        print(f"  {q['id']} {q['kind']:<12} {len(q['expected']):>2} expected  {q['question']}")


if __name__ == "__main__":
    main()
