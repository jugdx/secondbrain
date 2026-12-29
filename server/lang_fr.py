"""French language pack: everything that depends on the language the notes are written in.

The rest of the code base is language-neutral. This module holds the parts that only make sense for notes and questions
written in French: stop words, the keywords that map a question to a theme, the regular expressions that recognise the
shape of a question, and the texts sent to the local model (the extraction prompt and the planner prompt).

The prompts are deliberately kept in French: the extraction accuracy of the default model was measured with them, and
the notes themselves are French. To support another language, copy this module (``lang_en.py``...), translate its
content, and import it in ``schema.py`` and ``graph_brain.py`` instead of ``lang_fr``. Field names and enum values in the
JSON the model returns are the English ones from ``schema.py`` in every language.

Matching against a question is done on *folded* text (lower case, no accents, no punctuation: see ``schema.fold``), so the
patterns below are written without accents.
"""
import re

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# Words that carry no meaning for the lexical search (folded, no accents).
STOP = set("""a ai au aux avec ce ces cette dans de des du elle en est et il ils j je l la le les leur lui ma mais me mes moi mon ne ni nos notre nous
on ou par pas pour qu que quel quelle quelles quels qui sa se ses si son sur ta te tes toi ton tu un une vos votre vous y d s t n m c
quoi quand comment combien pourquoi tout toute tous toutes ete etre avoir fait faire sont suis es sommes etes plus tres bien aussi ici la
ca cela depuis ont avez avons peut peux faut dois doit sais sait notes note historique chronologie evolution on met""".split())

# The most frequent words of everyday French that name nothing: conjugated forms of the common verbs, prepositions,
# adverbs, determiners, numbers and vague adjectives. They are never evidence that two notes are about the same thing
# ("chez", "etait", "prochain" appear in almost any note), so the link rules ignore them. A word that names a subject
# ("boulanger", "velo", "pneu") must never be listed here. Folded text: lower case, no accents.
STOP |= set("""
etais etait etions etiez etaient serai seras sera serons serez seront serais serait seraient soit soient fus fut
avais avait avions aviez avaient aurai auras aura aurons aurez auront aurais aurait auraient aie ait eu eue eus eues ayant
fais faisait faisais faisions faisaient fais fera feras ferons ferez feront ferait ferais faite faits faites font fassent
va vas vais allons allez vont allait allais iront irai ira irait aller alle alles
peut peux pouvons pouvez peuvent pouvait pouvais pourra pourrait pourrais pourrions pouvoir pu
veux veut voulons voulez veulent voulait voulais voudrais voudrait vouloir voulu
doit dois devons devez doivent devait devais devrait devrais devoir du dus
voir vois voit voyons voyez voient voyait vu vue vus vues regarde regarder
dit dis disons dites disent disait dire
prendre prend prends prenons prenez prennent pris prise prenait mettre mets mettait mis mise
donner donne donnes donnent donnait donne passer passe passes passait passent passe parler parle parlait
penser pense penses pensait croire crois croit croyait trouver trouve trouvait trouves sembler semble semblait parait paraitre
rester reste restait venir viens vient venait venu venue arriver arrive arrivait sortir sort commencer commence
savoir sais sait savait savoir su connaitre connait
aujourd hui hier demain maintenant alors donc car comme encore deja toujours jamais souvent parfois peu beaucoup trop assez
moins autant tellement vraiment super genre truc trucs chose choses fois jour jours an ans annee annees mois semaine semaines
matin soir temps moment ensuite apres avant pendant puis enfin lors afin ainsi cependant pourtant tandis lorsque puisque parce
quoique ceci celui celle ceux celles lequel laquelle dont eux elles soi voila voici oui non ok etc deux trois quatre cinq six
sept huit neuf dix premier premiere derniere dernier dernieres derniers prochain prochaine prochains prochaines meme memes
autre autres certain certaine certains certaines chaque plusieurs quelque quelques aucun aucune rien personne quelqu quelqu un
nombreux nombreuse grand grande grands grandes petit petite petits petites bon bonne bons bonnes mauvais mauvaise nouveau
nouvelle nouveaux nouvelles vieux vieille beau belle gros grosse long longue haut haute bas basse seul seule vrai vraie
important importante possible sous vers chez entre contre sans selon malgre parmi jusqu jusque dessus dessous pres loin
ca cet cette ceci cela ici la bas devant derriere cote autour avoir etre mon ton son notre votre leur
bonjour merci tres bien mal mieux pire peut etre sinon soit lui meme tout tous toute toutes quand ou
j ai m a t as c est s est n est d un l un
""".split())

# The French word of each default theme. Theme ids are English, but the text search runs on French notes and questions:
# the index adds this word to each note so that "ma maison" in a question matches the theme ``home``.
# A theme that is not listed here (your own themes.json) is indexed under its id.
THEME_WORDS = {
    "children": "enfants", "sleep": "sommeil", "screens": "ecrans", "health": "sante", "family": "famille", "gifts": "cadeaux",
    "vehicles": "vehicules", "finances": "finances", "home": "maison", "renovation": "travaux", "computing": "informatique",
    "homelab": "serveur-maison", "clothing": "vetements", "career": "carriere", "team": "equipe", "leisure": "loisirs", "travel": "voyages",
    "admin": "administratif", "cooking": "cuisine", "garden": "jardin", "reading": "lecture", "sport": "sport",
    "neighborhood": "voisinage", "ideas": "idees",
}

# Words in a question that point to a theme (a prefix match on folded text).
THEME_KW = {
    "sleep": ["dort", "dormir", "dorm", "sommeil", "nuit", "cauchemar", "reveil", "coucher", "endorm"],
    "screens": ["ecran", "tele", "dessin anime", "tablette", "film"],
    "gifts": ["cadeau", "offert", "offrir", "anniversaire"],
    "vehicles": ["voiture", "moto", "velo", "vehicule", "garage", "suv", "permis"],
    "clothing": ["taille", "jean", "pointure", "chemise", "basket", "sneaker", "manteau", "ceinture"],
    "career": ["niveau", "review", "promotion", "carriere", "jury", "boulot", "travail"],
    "team": ["equipe", "ouverture", "astreinte", "collegue", "boulot"],
    "home": ["maison", "appartement", "humidite", "bruit", "vitrage", "syndic", "meuble", "etagere", "salon"],
    "computing": ["carte graphique", "carte sd", "gpu", "ordinateur"],
    "homelab": ["raspberry", "nas", "serveur", "modele"],
    "finances": ["budget", "argent", "euro"],
    "health": ["sante", "pediatre", "fievre", "dent", "kine", "vaccin", "docteur", "medecin"],
    "travel": ["voyage", "vacances", "week end", "gite"],
}
# Same for feelings and for note kinds.
FEELING_KW = {"worried": ["preoccupe", "inquiete", "souci", "stress"], "anxious": ["preoccupe", "inquiete", "souci", "stress"],
              "proud": ["fier", "en valeur", "felicit"], "frustrated": ["stress", "frustre", "enerve"], "annoyed": ["enerve", "agace"]}
KIND_KW = {"idea": ["idee"]}

# Shapes of questions (matched on the folded question).
THIS_YEAR = "cette annee"
PATTERNS = {
    "recent": re.compile(r"en ce moment|ces temps|recemment|dernierement"),
    "to_verify": re.compile(r"verifier|pas sur"),
    "timeline": re.compile(r"\b(ou en est|ou j en suis|historique|chronologie|que s est il passe|qu est ce qui s est passe)\b"),
    "list": re.compile(r"\b(quels|quelles|tout ce que|toutes?|liste|qu est ce que j ai note|qu est ce qui m a|qu est ce qui me)\b"),
    "value": re.compile(r"\b(quelle est|quel est|quelle taille|quelle pointure|quelle carte|de quelle|de quel|quel numero|numero|combien|quand|depuis quand|a combien)\b"),
    "cross": re.compile(r"mettre dans|pourrais"),
    "pending": re.compile(r"decisions? .*suspens|encore ouverts?|en suspens"),
    "gift_done": re.compile(r"(cadeaux?).*(faits?|offert)|offert"),
    "worry": re.compile(r"preoccupe|stress"),
    "numeric_answer": re.compile(r"combien|prix|cout|coute|a combien|pointure|taille|montant"),
}

# Words that make a note look like a secret in a French sentence (the English ones are in graph_store.py).
SECRET_WORDS = "mot de passe|mdp"

# What each kind of note means, as told to the model.
KIND_HELP = {
    "fact": "information durable sur ta vie ou ton passé (permis, maison, passeport)",
    "event": "quelque chose qui s'est passé ou que tu as fait (cadeau offert ou reçu, rendez-vous, sortie, repas testé)",
    "observation": "ce que tu as constaté ou la réaction de quelqu'un (nuit agitée, collègue qui a bien fait)",
    "project": "un projet ou une décision en cours, avec une suite à donner",
    "open_question": "une décision pas encore prise, des options encore ouvertes",
    "to_verify": "une information dont tu n'es pas sûr et qu'il faut vérifier",
    "rule": "une intention ou un principe sur ta façon de faire (je dois noter..., toujours prendre...)",
    "measurement": "une taille, une pointure ou une valeur personnelle qui peut changer, même dite en une phrase courte",
    "goal": "un but à atteindre à une échéance",
    "idea": "une idée pour plus tard, pas encore faite (idée de cadeau à acheter, de voyage, d'appli). Si la note dit que c'est fait ou raconte une réaction (offert, a adoré, n'a pas lâché), ce n'est PAS une idée",
}

EXTRACT_PROMPT = """Tu fiches une note personnelle écrite vite, par son auteur, pour un carnet. Réponds uniquement avec le JSON demandé.
La note a été écrite le {weekday} {written_on}.

- title : 4 à 10 mots, factuel, dans la langue de la note.
- kind : un seul parmi
{kinds}
- event_date : la date de ce dont parle la note, pas forcément la date d'écriture. Format AAAA-MM-JJ, ou AAAA-MM, ou AAAA. Résous « hier », « lundi dernier », « le 24 », « en juin » à partir de la date d'écriture. Si la note raconte quelque chose qui vient de se passer (« ce soir », « cette nuit », « aujourd'hui », ou sans aucune indication de temps), mets la date d'écriture. Pour un objectif ou un rendez-vous futur, la date visée. Chaîne vide seulement pour une information sans moment précis (une taille, une règle, une préférence, une décision pas encore datée).
- date_uncertain : vrai si l'auteur dit ne plus être sûr de la date.
- confidence : sure, uncertain (l'auteur doute d'un détail) ou to_verify (l'auteur dit qu'il faut vérifier).
- entities : les personnes, lieux, objets, marques, organisations, oeuvres, projets cités (champ category : person, place, object, brand, organization, work, project). Pour une personne ou un objet de l'annuaire, donne le nom canonique de l'annuaire. N'invente aucune entité absente de la note.
- themes : 1 à 4 thèmes parmi la liste.
- keywords : 0 à 5 mots précis tirés de la note.
- feeling : le ton de l'auteur (indicatif : il est gardé sur la fiche mais ne sert pas à chercher). Champ label parmi la liste et intensity (1 faible, 2 moyenne, 3 forte). neutral si la note est purement factuelle ou en cas de doute.
- status : open (rien n'est réglé), in_progress (on agit dessus), resolved (terminé), not_applicable (rien à suivre).
- impact : 1 (anecdote), 2 (compte), 3 (important pour l'auteur).
- attribute et value : seulement pour une mesure (ex. attribute « taille jean droit Uniqlo », value « 38 L30 »), sinon chaînes vides.
- text : la note réécrite en phrases complètes et autonomes. N'ajoute AUCUNE information ni AUCUN chiffre absents de la note.

Thèmes disponibles :
{themes}

Annuaire des personnes et objets connus (nom canonique : manières de les désigner) :
{registry}"""
EMPTY_REGISTRY = "  (vide)"

PLAN_PROMPT = """Tu transformes une question sur un carnet de notes personnelles en plan de recherche. Réponds uniquement avec le JSON demandé.
Nous sommes le {today}. Les notes sont des fiches avec : kind, themes, entities (personnes, objets, lieux), feeling, status, date.

Modes :
- list : l'utilisateur veut TOUTES les notes qui répondent à un critère exact (« tous les cadeaux de 2026 », « tout sur ma femme », « ce qui me préoccupe »). Remplis les filtres.
- value : l'utilisateur veut une valeur précise, la plus récente (« quelle taille de jean », « quand ai-je eu mon permis »).
- timeline : l'utilisateur veut le déroulé d'un sujet dans le temps (« où en est mon projet de... », « historique de... »).
- associative : l'utilisateur cherche des causes ou des liens autour d'un sujet (« pourquoi... », « qu'est-ce qui aide... »).
- cross : la question relie deux sujets de thèmes différents.
- to_verify : l'utilisateur veut les informations incertaines à vérifier.

Filtres : kinds (parmi {kinds}), themes (parmi la liste ci-dessous), entities (noms canoniques de l'annuaire ou entités connues), year (0 si aucune), statuses (open, in_progress pour « encore ouvert/en suspens »), feelings (labels), since (AAAA-MM-JJ pour « en ce moment » = les 30 derniers jours, sinon chaîne vide). search_text : les mots utiles de la question, sans les mots vides ; ajoute les synonymes que tu connais (ex. « permis B » pour « permis voiture »).
Ne mets un filtre que si la question le demande clairement.

Thèmes : {themes}
Annuaire : {registry}
Entités connues : {known}

Exemples (sur d'autres sujets) :
Q : Combien j'ai payé le plombier en mars ? -> {{"mode":"value","kinds":[],"themes":["home","finances"],"entities":[],"year":0,"statuses":[],"feelings":[],"since":"","search_text":"plombier payé euros mars"}}
Q : Tous mes rendez-vous chez le médecin cette année -> {{"mode":"list","kinds":["event"],"themes":["health"],"entities":[],"year":{year},"statuses":[],"feelings":[],"since":"","search_text":"médecin rendez-vous"}}
Q : Pourquoi ma sœur est de mauvaise humeur depuis quelque temps ? -> {{"mode":"associative","kinds":[],"themes":["family"],"entities":["Clémence"],"year":0,"statuses":[],"feelings":[],"since":"","search_text":"mauvaise humeur énervée"}}
Q : Où en est mon projet de terrasse ? -> {{"mode":"timeline","kinds":[],"themes":["renovation","home"],"entities":[],"year":0,"statuses":[],"feelings":[],"since":"","search_text":"terrasse"}}
Q : Qu'est-ce qui m'a énervé récemment ? -> {{"mode":"list","kinds":[],"themes":[],"entities":[],"year":0,"statuses":[],"feelings":["annoyed","frustrated"],"since":"{since}","search_text":""}}"""
