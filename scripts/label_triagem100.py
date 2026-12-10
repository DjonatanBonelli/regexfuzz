"""Rótulos do agente para a amostra de 100 (decididos caso a caso; ver findings/triagem.md)."""
import csv, json
G = {
 "C1": "T001 T003 T004 T008 T011 T012 T013 T018 T019 T020 T025 T030 T032 T033 T034 T036 T042 T049 T051 T055 T056 T059 T060 T062 T063 T064 T065 T067 T070 T072 T073 T074 T075 T078 T081 T083 T085 T087 T089 T090 T092 T096 T097 T098",
 "C2": "T002 T014 T086",
 "C3": "T005 T006 T007 T009 T010 T017 T022 T023 T024 T026 T027 T031 T035 T038 T039 T040 T043 T044 T045 T046 T048 T050 T052 T053 T054 T057 T066 T068 T071 T076 T077 T080 T082 T093 T094 T095 T099 T100",
 "C4": "T016 T091",
 "C5": "T021 T028 T029 T037 T041 T047 T058 T061 T069 T084 T088",
 "X03": "T015",
 "P1100": "T079",
}
L = {
 "C1": ("dialeto", "backref para grupo aberto ou não participante",
        "JS: referência a grupo sem captura (ou ainda aberto) casa vazio (ECMA-262, 22.2.2.7.2 BackreferenceMatcher); PCRE2: a referência falha (pcre2pattern, Backreferences); re e regex recusam referência a grupo aberto ou falham com grupo não participante"),
 "C2": ("dialeto", "JS zera as capturas a cada iteração",
        "JS: as capturas do corpo do quantificador são zeradas a cada iteração (ECMA-262, 22.2.2.3.1 RepeatMatcher); nos outros motores o grupo guarda o valor da última iteração em que participou"),
 "C3": ("dialeto", "iteração vazia de quantificador",
        "JS rejeita iteração que não consome nada (ECMA-262, 22.2.2.3.1 RepeatMatcher); PCRE2 aceita a iteração vazia e passa ao item seguinte (pcre2pattern, parágrafo sobre (a?)*); re e regex fazem o mesmo que o PCRE2; o RE2 coincide com o JS"),
 "C4": ("dialeto", "sintaxe {,n} ou {,}",
        "Python lê {,n} e {,} como quantificador {0,n}/{0,}; no JS (Anexo B) {,n} é literal; no PCRE2 {,n} é quantificador desde 10.43, mas {,} continua literal (pcre2pattern, Repetition)"),
 "C5": ("dialeto", "$ antes do \\n final",
        "$ casa antes do \\n final no Python e no PCRE2 (__doc__ do re; pcre2pattern, Circumflex and dollar); no RE2 só no fim do texto (doc/syntax.txt) e no JS sem flag m (ECMA-262)"),
 "X03": ("suspeita", "classe negada que cobre tudo (regex)",
         "[^\\W\\w] deveria ser classe vazia e casa qualquer caractere no regex; mesma causa de X03 (sem relato encontrado nos trackers)"),
 "P1100": ("suspeita", "PCRE2: auto-possessificação antes de grupo opcional possessivo (bug conhecido)",
           "c* vira c*+ antes de (?>])?+ (pcre2test /B); com (*NO_AUTO_POSSESS) casa; auto-possessificação é otimização e não deveria mudar o resultado (pcre2api, PCRE2_NO_AUTO_POSSESS); já relatado em PCRE2Project/pcre2#1100, aberto"),
}
lab = {i: k for k, v in G.items() for i in v.split()}
recs = [json.loads(l) for l in open("findings/amostra_triagem100.jsonl")]
assert sorted(lab) == sorted(r["id"] for r in recs), set(r["id"] for r in recs) ^ set(lab)
with open("findings/triagem100.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "assinatura_grossa", "motor", "regex_min", "string_min", "op", "rotulo", "causa", "justificativa"])
    for r in recs:
        rot, causa, just = L[lab[r["id"]]]
        w.writerow([r["id"], r["coarse"], "+".join(r["minority"]), r["min_pattern"], r["min_string"], r["op"], rot, causa, just])
from collections import Counter
print(Counter(L[lab[i]][1] for i in lab)); print(Counter(L[lab[i]][0] for i in lab))
