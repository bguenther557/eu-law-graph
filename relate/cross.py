"""Occurrence dispositions for the frozen selected@1.0 cross-document migration.

Input order and byte verification are part of the caller's snapshot contract.
References in links are (document index, JSON Pointer), not global edge IDs.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
import re


CENTRAL = 11
PRODUCER = 8
DERIVED = "celex:32024R1689@derived-post-amendment-32026R1744:eng"
AI = "celex:32024R1689@oj:eng"
AMENDING = "celex:32026R1744@oj:eng"
ACT_2392 = "celex:32025R2392@oj:eng"
ARTICLE_50 = "celex:52026XC06005@oj:eng"
CRA_GUIDANCE = "commission-guidance:C2026-5252-FINAL@final:eng"
ORDER = (
    "celex:32016R0679@oj:eng", "celex:32022R2554@oj:eng", "celex:32024R1774@oj:eng",
    AI, "celex:32024R2690@oj:eng", "celex:32024R2847@oj:eng", ACT_2392,
    None, AMENDING, CRA_GUIDANCE, ARTICLE_50,
)


def _require(ok, label):
    if not ok:
        raise ValueError(f"Invalid cross-document binding: {label}")


def _digest(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + sha256(value.encode("utf-8")).hexdigest()


def _registry(c, m):
    docs = c["documents"]
    by_key = {row["document_key"]: row for row in docs}
    selection = c["research_audit"]["incremental_52026XC06005"]
    sources = selection["source_selection"]
    _require(len(docs) == len(by_key) == 10 and set(sources) == set(by_key), "registry")
    binding = c["corpus_binding"]
    _require(_digest(docs) == binding["document_records_sha256"], "document records SHA-256")
    for i, key in enumerate(ORDER):
        if key is None:
            continue
        doc, sel = by_key[key], sources[key]
        path = doc["artifact_path"]
        _require(m[i]["source"] == "original/" + path and sel["document_key"] == key
                 and doc["artifact_identifier"] == binding["repository_identity"] + ":" + path
                 and "sha256:" + m[i]["source_sha256"] == doc["artifact_sha256"]
                 == sel["mapped_artifact_sha256"], key)
    alt = selection["alternate_rendition"]
    _require(alt["celex"] == "32025R2392" and alt["selected"] == by_key[ACT_2392]["artifact_path"]
             and alt["other"] != alt["selected"] and m[7]["source"] == "original/" + alt["other"]
             and alt["other_sha256"] == "sha256:" + m[7]["source_sha256"], "alternate rendition")
    return by_key


def _row(status, why, src="", dst="", links=()):
    return {"status": status, "why": why, "src": src, "dst": dst,
            "links": [[CENTRAL, f"/edges/{j}"] for j in links]}


def _pair_key(edge):
    # Only the pair ledger groups a derived expression with its base act.
    return frozenset(AI if key == DERIVED else key for key in
                     (edge["source"]["document_key"], edge["target"]["document_key"]))


def _pairs(c, registry, rows):
    audit, edges = c["research_audit"], c["edges"]
    pairs = audit["bounded_pair_records"]
    expected = {frozenset(pair) for pair in combinations(registry, 2)}
    _require(len(pairs) == audit["pair_count"] == c["validation"]["pair_count"] == len(expected),
             "pair inventory")
    incident = defaultdict(list)
    for j, edge in enumerate(edges):
        pair = _pair_key(edge)
        _require(pair in expected, f"unregistered pair /edges/{j}")
        incident[pair].append(j)
    for j, rec in enumerate(pairs):
        ptr = f"/research_audit/bounded_pair_records/{j}"
        pair = frozenset(rec["document_pair"])
        _require(len(rec["document_pair"]) == 2 and pair in expected and rec["assessed"] is True
                 and rec["search_scope"] and rec["assessment_records"] and rec["non_absence_disclaimer"], ptr)
        expected.remove(pair)
        links = incident[pair]
        ids = Counter(edges[n]["edge_id"] for n in links)
        coverage = rec["coverage_status"]
        _require(coverage in {"assessed_with_candidates", "assessed_but_missing_bounded_pair_record"}
                 or (coverage in {"bounded_no_result", "scanned_no_candidates"} and not links)
                 or (coverage == "relations_emitted" and links), ptr + " coverage")
        bounded = coverage != "assessed_but_missing_bounded_pair_record"
        _require(all(entry["bounded"] is bounded for entry in rec["assessment_records"]), ptr + " bounds")
        if coverage in {"bounded_no_result", "scanned_no_candidates"}:
            _require(rec["merged_candidate_count"] == rec["normalized_unique_candidate_count"] == 0,
                     ptr + " no-result record")
        # Early pairs have candidate counts, NOT an assertion-ID ledger.
        if ARTICLE_50 in pair:
            fields = {"accepted_count", "accepted_edge_ids"}
        elif ACT_2392 in pair:
            fields = {"selected_edge_count", "selected_edge_ids"}
        elif CRA_GUIDANCE in pair:
            fields = {"selected_edge_count"}
        else:
            fields = set()
        _require(fields <= rec.keys(), ptr + " profile")
        for k in ("accepted_count", "selected_edge_count"):
            if k in rec:
                _require(type(rec[k]) is int and rec[k] == len(links), ptr + "/" + k)
        for k in ("accepted_edge_ids", "selected_edge_ids"):
            if k in rec:
                _require(isinstance(rec[k], list) and Counter(rec[k]) == ids, ptr + "/" + k)
        basis = ("ID ledger" if any(k.endswith("_ids") for k in fields) else
                 "count only" if fields else "reconstructed incidence; no selected IDs or count")
        rows[CENTRAL, ptr] = _row("review", f"{coverage}; {len(links)} selected occurrences; {basis}",
                                  links=links)
    for name, key in (("incremental_32025R2392", ACT_2392), ("incremental_52026XC06005", ARTICLE_50)):
        inc = audit[name]
        scope = [pair for pair in incident if key in pair and (key == ARTICLE_50 or ARTICLE_50 not in pair)]
        used = [edges[n]["edge_id"] for pair in scope for n in incident[pair]]
        _require(inc["new_document_key"] == key and inc["added_pair_records"] == len(scope)
                 and inc["new_document_artifact_sha256"] == registry[key]["artifact_sha256"]
                 and Counter(inc["accepted_edge_ids"]) == Counter(used), name)


def _index_units(d):
    """Index only text-bearing blocks, not local projections or citation stubs."""
    units = {}
    for i, key in enumerate(ORDER):
        if key is None:
            continue
        doc = d[i]
        block = doc.get("recitals_and_articles", doc)
        blocks = ([*block.get("recitals", []), *block.get("article_paragraphs", [])]
                  if isinstance(block, dict) else list(block))
        blocks.extend(doc.get("nodes", []))
        blocks.extend(doc.get("annex_points", []))
        if key == ACT_2392:
            blocks.extend(doc["preamble"])
        for node in blocks:
            ref = key + "/" + node["id"]
            _require(ref not in units, ref)
            units[ref] = node["canonical_ref"], node["text"]
        title = {0: "title", 1: "official_long_title", 2: "official_long_title", 3: "official_title",
                 4: "document", 5: "title", 8: "title"}.get(i)
        if title:
            units[key + "/act-title"] = (key.split("@")[0] + "/act-title", doc["metadata"][title])
        if i == 2:
            citation = doc["metadata"]["akn4eu_preamble"]["akn4eu_citations"][1]
            units[key + "/preamble-citation-2"] = (key.split("@")[0] + "/preamble-citation-2", citation["text"])
    return units


def _check_endpoints(c, docs, units):
    aliases = c["research_audit"]["incremental_52026XC06005"]["historical_path_aliases"]
    provenance = c["qa_provenance"]
    projection = provenance["incremental_52026XC06005"]["derived_projection_sha256"]
    legacy = provenance["prior_review_provenance"]["prior_review_provenance"]
    _require(any(r["sha256"] == projection and r["path"].endswith("32024R1689-derived-32026R1744.json")
                 for r in legacy["resolution_artifacts"]), "derived projection history")
    refs = set()
    for edge in c["edges"]:
        for side in ("source", "target"):
            node = edge[side]
            key, ref, path = node["document_key"], node["canonical_ref"], node["artifact_path"]
            refs.add(ref)
            expression, language = key.split("@")[1].split(":")
            celex = None if key == CRA_GUIDANCE else key.split("@")[0].removeprefix("celex:")
            local = ref.removeprefix(key + "/")
            _require(ref.startswith(key + "/") and local and node.get("local_node_id", local) == local
                     and node.get("expression", expression) == expression
                     and node.get("language", language) == language and node.get("celex", celex) == celex,
                     ref)
            alias = node["artifact_canonical_ref"]
            if key == DERIVED:
                qualifiers = edge["qualifiers"]
                _require(side == "target" and edge["source"]["document_key"] == AMENDING
                         and edge["relation"] == "amends" and ref == alias
                         and path == "derived/934083d792a21fd1/projection.json"
                         and qualifiers["derived_target_status"] == "non-official-derived-projection"
                         and qualifiers["derived_target_disclaimer"] and qualifiers["resolved_unresolved_id"], ref)
                continue
            doc = docs[key]
            _require(aliases.get(path, path) == doc["artifact_path"]
                     and node.get("artifact_sha256", doc["artifact_sha256"]) == doc["artifact_sha256"], ref)
            if local == "act":
                _require(alias in (None, key), ref)
            else:
                _require(ref in units and units[ref][0] == alias, ref)
    _require(len(refs) == c["validation"]["endpoint_count"], "distinct endpoints")


_FINAL = {"independent_qa_rounds": 2, "projection_stage": "post_qa2_selected_final", "status": "accepted"}
_APPLIED = {
    "accept", "accepted", "accepted_with_correction", "accepted_unchanged", "accepted_with_changes",
    "accept_source_fidelity", "accept_as_canonical_and_resolve_predicate_conflict",
    "accept_with_qualifier_clarification", "accept_and_deduplicate", "accept_with_changes",
    "accept_with_required_field_repair", "accept_with_repair", "revise", "replacement", "repair",
    "revise_predicate_and_fields", "revise_predicate_direction_and_fields",
    "revise_predicate_direction_and_dimensions", "revise_predicate_direction_evidence_and_dimensions",
}


def _short_name(path):
    return re.sub(r"^provenance/imported/[0-9a-f]{16}-", "", path)


def _review_register(c):
    provenance = c["qa_provenance"]
    old = provenance["prior_review_provenance"]["prior_review_provenance"]
    profiles = {ARTICLE_50: ("C(2026) 7702 final", provenance["incremental_52026XC06005"]),
                ACT_2392: ("32025R2392", old["incremental_32025R2392"]),
                CRA_GUIDANCE: ("C(2026) 5252 final", old["incremental_c2026_5252"])}

    def entries(records):
        return {(_short_name(r["path"]), r["sha256"]) for r in records
                if re.fullmatch(r"sha256:[a-f0-9]{64}", r["sha256"])}

    register = {}
    for key, (label, profile) in profiles.items():
        locator = [profile["locator_recheck"]] if "locator_recheck" in profile else []
        register[key] = (label, entries(profile["qa1_artifacts"]), entries(profile["qa2_artifacts"]),
                         entries(profile.get("delta_reviews", [])), entries(locator))
    resolution = {path for path, _ in entries(old["resolution_artifacts"])}
    register[None] = tuple(
        {path for path, _ in entries(old[k])} | (resolution & {extra})
        for k, extra in (("qa1_artifacts", "resolution-reqa-source-fidelity.json"),
                         ("qa2_artifacts", "resolution-reqa-legal-mechanical.json"))
    )
    return register


def _review_gap(edge, register):
    # review_state is the incoming candidate state, not the final review decision.
    if edge.get("review") != _FINAL:
        return "no final two-round acceptance"
    if edge.get("review_state") not in {None, "candidate", "qa1_replacement", "qa2_repair_candidate",
                                      "qa2_repaired_candidate", "qa2_authorized_repair"}:
        return "unknown or conflicting historical review state"
    qa = edge.get("qa_provenance") or {}
    profile = next((k for k in register if k in _pair_key(edge)), None)
    if profile:
        label, first, second, followup, locator = register[profile]
        one, two = [set((_short_name(r.get("path", "")), r.get("sha256")) for r in qa.get(k, []))
                    for k in ("qa1_decisions", "qa2_decisions")]
        # Late additions cite the proposing QA2 and a separate delta reviewer.
        if (qa.get("incremental_document") != label or not one or not two
                or {h for p, h in one} & {h for p, h in two}
                or not two <= (second | followup | locator)
                or not ((one <= first and two & second) or (one <= second and two & followup))):
            return "incremental review references incomplete or unbound"
    else:
        if "qa2_promotion" in qa:
            return "QA2 promotion only; independent follow-up not linked to this candidate"
        for k, allowed in zip(("decisions", "qa2_decisions"), register[None]):
            decisions = qa.get(k, [])
            if not any(r.get("qa_artifact") in allowed for r in decisions):
                return f"missing baseline {k}"
            for record in decisions:
                if record == {"decision": "repair", "qa_artifact": "qa2-integration-binding-instruction"}:
                    continue  # An instruction can accompany, not replace, an actual review.
                if record.get("decision") not in _APPLIED or record.get("qa_artifact") not in allowed:
                    return f"unsupported baseline {k}"
    return ""


_SOURCE_ROLES = {
    "analytical": {"analytical_source", "source_anchor"},
    "explicit_normative": {"operative_source"},
    "explicit_recital": {"operative_source", "guidance_source", "interpretive_identity_support"},
    "formal_metadata": {"guidance_source", "explicit_source", "operative_source"},
}


def _anchor_ok(anchor, edge, units):
    ref, quote = anchor.get("canonical_ref", ""), anchor.get("quote")
    doc = ref.partition("/")[0]
    celex = None if doc == CRA_GUIDANCE else doc.partition("@")[0].removeprefix("celex:")
    if (not isinstance(quote, str) or not quote.strip() or anchor.get("quote_sha256") != _digest(quote)
            or not anchor.get("locator") or anchor.get("exact_substring_verified", True) is not True
            or anchor.get("document_key", doc) != doc or anchor.get("document_celex") != celex):
        return False
    if doc == DERIVED:
        # The projection is not a new official document: bind its whole text to
        # the existing amending provision, not just to another staged quote.
        if (ref != edge["target"]["canonical_ref"]
                or quote not in units[edge["source"]["canonical_ref"]][1]):
            return False
        alias, text = ref, quote
    elif ref in units:
        alias, text = units[ref]
    else:
        return False
    digest = _digest(text)
    return (anchor.get("artifact_canonical_ref") == alias and anchor.get("node_ref", alias) == alias
            and quote in text and anchor.get("node_content_sha256") == digest
            and anchor.get("node_text_sha256", digest[7:]) == digest[7:])


def _evidence_gaps(edge, units):
    mode, anchors = edge.get("assertion_mode"), edge.get("evidence") or []
    roles = {"source": _SOURCE_ROLES.get(mode, set()),
             "target": {"analytical_target", "target_anchor"} if mode == "analytical"
             else {"referenced_target"}}
    valid = [a for a in anchors if _anchor_ok(a, edge, units)]
    if len(valid) != len(anchors):
        yield "evidence quote, unit text, locator or digest mismatch"
    for side, allowed in roles.items():
        node = edge[side]
        ref = node["canonical_ref"]
        refs = {ref}
        if ref.endswith("/act"):
            # Some act references cite a separately addressed title. A matching
            # title hash is essential; an article or a preamble is not an alias.
            if node["document_key"] == ORDER[0]:
                yield f"{side} title labels a mapping, not official act text"
            refs.add(ref + "-title")
        if not any(a["canonical_ref"] in refs and a.get("anchor_role") in allowed
                   and a["node_content_sha256"] == node.get("node_content_sha256") for a in valid):
            yield f"{side} lacks an exact endpoint anchor with the required role and digest"


# Preserve the selected vocabulary, not the set of all future permitted predicates.
_KINDS = {
    "analytical": {"scope_overlaps_with", "co_applies_with", "complements", "requirement_corresponds_to",
                   "control_evidence_relevant_to", "potentially_conflicts_with"},
    "terminological": {"concept_maps_to", "partially_overlaps_with"},
    "formal": {"has_legal_basis_in", "explicitly_references", "amends", "delegated_under"},
    "coordination": {"references_with_role", "assigns_authority_designated_under", "applies_procedure_of",
                     "makes_eligible_for", "deems_compliance_with"},
}
_SYMMETRIC = {"scope_overlaps_with", "co_applies_with", "requirement_corresponds_to",
              "partially_overlaps_with", "potentially_conflicts_with"}
_ROLES = {"scope_condition", "classification_condition", "evidence_requirement", "procedure",
          "complementary_assessment", "definition", "authority", "exception_condition"}


def _claim_gaps(edge):
    kind, family = edge.get("relation"), edge.get("relation_family")
    mode, effect = edge.get("assertion_mode"), edge.get("legal_effect")
    qualifiers = edge.get("qualifiers") or {}
    direction = "symmetric" if kind in _SYMMETRIC else "directed"
    if not edge.get("edge_id") or not (edge.get("reasoning") or "").strip():
        yield "missing claim identity or reasoning"
    if (kind not in _KINDS.get(family, set()) or edge.get("scope") != "inter_document"
            or edge.get("directionality") != direction):
        yield "predicate, family, scope or direction not supported"
    if kind == "references_with_role" and edge.get("reference_role") not in _ROLES:
        yield "no supported reference role"
    if not all(isinstance(qualifiers.get(k), list) for k in ("conditions", "exceptions", "residual_requirements")):
        yield "qualifier record incomplete"
    if mode == "analytical":
        if (family not in {"analytical", "terminological"} or effect != "none_asserted"
                or not all(edge.get(k) for k in ("bridge_proposition", "counterevidence_search",
                                                  "comparison_dimensions", "residual_differences",
                                                  "no_legal_effect_disclaimer"))):
            yield "analytical safeguards missing or effect asserted"
    elif (family == "analytical" or mode not in _SOURCE_ROLES
          or (mode == "explicit_recital" and effect != "interpretive")
          or (mode == "explicit_normative" and effect != "binding")
          or (mode == "formal_metadata" and effect not in {"interpretive", "none_asserted", "binding"})
          or (mode == "formal_metadata" and effect == "binding" and kind not in {"has_legal_basis_in", "delegated_under"})
          or (effect == "binding" and edge["source"]["document_key"] in {ARTICLE_50, CRA_GUIDANCE})):
        yield "mode or legal effect not supported"
    if (edge["source"]["canonical_ref"] == AI + "/recital-78"
            and edge["target"]["document_key"] == ORDER[5] and not qualifiers.get("identity_resolution")):
        yield "proposal identity resolution absent"


def _selected(c, rows, units):
    edges, validation = c["edges"], c["validation"]
    _require(c["schema"] == "akn4eu/cross-relations-selected@1.0"
             and len(edges) == validation["edge_count"] == 960
             and validation["document_count"] == 10 and validation["status"] == "pass"
             and validation["errors"] == [] and validation["gates"]
             and all(v is True for v in validation["gates"].values()), "selection validation")
    _require(c["corpus_binding"]["source_successor_artifact_identifier"] == "urn:" + _digest(edges),
             "selected occurrence digest")
    register = _review_register(c)
    for j, edge in enumerate(edges):
        source, target = edge["source"]["canonical_ref"], edge["target"]["canonical_ref"]
        gaps = [*_claim_gaps(edge), *_evidence_gaps(edge, units)]
        if review_gap := _review_gap(edge, register):
            gaps.append(review_gap)
        if edge.get("confidence") != "high":
            gaps.append("confidence is not high")
        why = "; ".join(gaps) or "central selection; final review and both endpoint anchors verified"
        if edge["target"]["document_key"] == DERIVED:
            why += "; derived expression, not an official consolidation"
        # The source assessments still describe the links they originally accepted.
        # The later guidance expressly uses these superseded OJ addresses only as
        # locators. Do not silently substitute the replacing text or assert currency.
        former = (edge['source']['document_key'] == ARTICLE_50 and
                  edge['target']['document_key'] == AI and
                  target.split('/')[-1] in {'article-Art4-Para1','article-Art50-Para7',
                                           'article-Art75-Para1','article-Art111-Para2'} and
                  edge['relation_family'] in ('formal','coordination'))
        if former:
            why = 'Historical address only: original target replaced by Regulation (EU) 2026/1744; no retargeting. ' + why
        rows[CENTRAL, f"/edges/{j}"] = _row('historical' if former else 'hint' if gaps else 'confirmed', why, source, target)
        # Index explicit findings separately. Path/digest-only references and
        # the final review envelope remain fields of their parent occurrence.
        qa = edge.get("qa_provenance") or {}
        base = f"/edges/{j}/qa_provenance/"
        for name in ("decisions", "qa1_decisions", "qa2_decisions"):
            for k, item in enumerate(qa.get(name, [])):
                if "decision" in item:
                    rows[CENTRAL, base + f"{name}/{k}"] = _row(
                        "review", f"{name}: {item['decision']}", source, target, [j])
        if "qa2_promotion" in qa:
            rows[CENTRAL, base + "qa2_promotion"] = _row(
                "review", "historical QA2 promotion", source, target, [j])


def _overlaps(producer, edge):
    """Narrow evidence for an overlap, not a finding of equivalence or identity."""
    kind = producer["relation"]
    if edge["relation"] != kind and (kind, edge["relation"]) != ("explicitly_references", "references_with_role"):
        return False
    unit = producer["target_unit"]
    local = edge["target"]["canonical_ref"].partition("/")[2]
    if unit == local or unit == "act":
        return True
    if kind != "amends":
        return False
    if unit == "articles-Art75a-Art75d":
        return local in {"article-Art75a", "article-Art75b", "article-Art75c", "article-Art75d"}
    # Match only an explicitly finer address, never e.g. Art1 to Art10.
    return local.startswith(unit + "-") and unit.startswith(("article-Art", "annex-"))


def _producer(d, units, rows):
    graph, edges = d[PRODUCER], d[CENTRAL]["edges"]
    registered = {key.partition("@")[0][6:]: key for key in ORDER if key and key.startswith("celex:")}
    candidates = defaultdict(list)
    addresses = set(units)
    for j, edge in enumerate(edges):
        addresses.add(edge["target"]["canonical_ref"])
        candidates[edge["source"]["canonical_ref"], edge["target"].get("celex")].append(j)
    inventory = graph["cross_document_relations"]
    _require(len(inventory) == 83, "producer inventory")
    for j, p in enumerate(inventory):
        ptr = f"/cross_document_relations/{j}"
        local, celex, target = p["source"], p["target_celex"], p["target_unit"]
        original = p["target_canonical_ref"]
        _require(original == f"celex:{celex}#{target}"
                 and _digest({k: v for k, v in p.items() if k != "content_sha256"})
                 == "sha256:" + p["content_sha256"], ptr)
        ref = AMENDING + "/" + local
        if p["source_type"] == "legal_act":
            _require(local == "act-32026R1744", ptr)
            text = graph["document_structure"]["preamble_text"]
        else:
            alias, text = units[ref]
            _require(p.get("source_canonical_ref", alias) == alias, ptr)
        _require(p["source_quote"] and p["source_quote"] in text, ptr + "/source_quote")
        if celex not in registered:
            rows[PRODUCER, ptr] = _row("open", "outside registered corpus; target text unavailable; "
                                       "not a rejection on the merits", local, original)
            continue
        links = [n for n in candidates[ref, celex] if _overlaps(p, edges[n])]
        exact = registered[celex] + "/" + target
        # Never choose a single finer address on behalf of a broad assertion.
        dst = exact if exact in addresses else original
        if not links:
            basis = "no central overlap for this source and target"
        elif any(edges[n]["relation"] != p["relation"] for n in links):
            basis = "related central selection with different predicate"
        elif len(links) > 1:
            basis = f"{len(links)} narrower central selections; not a single endpoint"
        elif edges[links[0]]["target"]["canonical_ref"] == exact:
            basis = "same endpoints and predicate; distinct rationale and evidence"
        else:
            basis = "central selection at a narrower or derived address"
        if any(edges[n]["target"]["document_key"] == DERIVED for n in links):
            basis += "; includes non-official derived expression"
        if any(rows[CENTRAL, f"/edges/{n}"]["status"] != "confirmed" for n in links):
            basis += "; includes withheld central occurrence"
        if not p.get("target_quote"):
            basis += "; producer has no target quote"
        elif exact not in units or p["target_quote"] not in units[exact][1]:
            basis += "; producer target quote not verified"
        basis += "; no separate central review of this producer wording"
        rows[PRODUCER, ptr] = _row("hint", basis, local, dst, links)


def _audit(c, units, rows):
    audit, rejected, checks = c["research_audit"], c["rejected_summary"], c["validation"]
    newest = audit["incremental_52026XC06005"]
    delta = [e for e in c["edges"] if ARTICLE_50 in _pair_key(e)]
    linked = {e[s]["canonical_ref"] for e in delta for s in ("source", "target")
              if e[s]["document_key"] == ARTICLE_50}
    all_points = {ref for ref in units if ref.startswith(ARTICLE_50 + "/guidance-point-")}
    omitted = {str(int(ref.rsplit("-", 1)[1])) for ref in all_points - linked}
    _require(len(newest["outside_corpus"]) == 27 and len(audit["missing_qa1_candidates"]) == 2
             and len(audit["incremental_32025R2392"]["excluded_relation_classes"]) == 5
             and len(delta) == checks["added_edge_count"] == checks["edge_count"] - checks["base_edge_count"]
             and len(linked) == newest["linked_guidance_points"] and set(newest["unlinked_points"]) == omitted
             and len(all_points) == newest["guidance_points_assessed"]
             and Counter(e["relation_family"] for e in delta) == newest["new_relations_by_family"]
             and Counter(e["assertion_mode"] for e in delta) == newest["new_relations_by_mode"],
             "incremental assessment totals")
    impact = newest["prior_unresolved_impact"]
    unresolved = c["unresolved"]
    _require(len(unresolved) == checks["unresolved_count"] == 21 and
             len({r["unresolved_id"] for r in unresolved}) == len(unresolved), "unresolved inventory")
    prior_ids = Counter(r["unresolved_id"] for r in unresolved if r["source"] != "incremental-52026XC06005")
    reconciliation = c["qa_provenance"]["incremental_52026XC06005"]["reconciliation"]
    _require(Counter(impact["reviewed_ids"]) == prior_ids and impact["review_sha256"] == reconciliation["sha256"],
             "prior unresolved review")
    _require(len(rejected["decisions"]) == rejected["count"] == checks["rejected_count"] == 95,
             "rejection inventory")
    aliases = {alias: ref for ref, (alias, _) in units.items()}
    for edge in c["edges"]:
        for side in ("source", "target"):
            ref = edge[side]["canonical_ref"]
            if ref.endswith("/act"):
                aliases[ref.partition("@")[0]] = ref
    for j, item in enumerate(unresolved):
        payload = item["original_payload"]
        raw = payload.get("source_ref", payload.get("source"))
        source = raw if raw in units else aliases.get(raw, "")
        # Do not parse a target out of prose or select one member of a group.
        _require(item["reason"] and item["disposition"].startswith("remain_unresolved_"), item["unresolved_id"])
        rows[CENTRAL, f"/unresolved/{j}"] = _row("open", item["disposition"] + ": " + item["reason"], source)
    for j, r in enumerate(rejected["decisions"]):
        ptr = f"/rejected_summary/decisions/{j}"
        _require(r["reason"] and (r.get("candidate_id") or r.get("old_edge_id")), ptr)
        rows[CENTRAL, ptr] = _row("historical", r.get("reason_code", "rejected") + ": " + r["reason"])
    for j, item in enumerate(audit["missing_qa1_candidates"]):
        src, dst = aliases.get(item["source"], ""), aliases.get(item["target"], "")
        links = [n for n, e in enumerate(c["edges"]) if e["source"]["canonical_ref"] == src
                 and e["target"]["canonical_ref"] == dst and e["relation"] == item["relation"]]
        why = "prior QA1 finding; " + ("subsequent matching selection" if links else "no exact selection")
        rows[CENTRAL, f"/research_audit/missing_qa1_candidates/{j}"] = _row(
            "historical" if links else "hint", why, src, dst, links)
    for j, name in enumerate(audit["incremental_32025R2392"]["excluded_relation_classes"]):
        ptr = f"/research_audit/incremental_32025R2392/excluded_relation_classes/{j}"
        rows[CENTRAL, ptr] = _row("review", "excluded from that increment: " + name)
    base = "/research_audit/incremental_52026XC06005/"
    rows[CENTRAL, base + "prior_unresolved_impact"] = _row("review", impact["assessment"])
    rows[CENTRAL, base + "alternate_rendition"] = _row("review", newest["alternate_rendition"]["reason"])
    for j, _ in enumerate(newest["assessment_notes"]):
        rows[CENTRAL, base + f"assessment_notes/{j}"] = _row("review", "bounded incremental assessment")
    for point, reason in newest["unlinked_points"].items():
        _require(point.isdecimal(), "unlinked point")
        rows[CENTRAL, base + "unlinked_points/" + point] = _row("review", reason)
    for j, item in enumerate(newest["outside_corpus"]):
        ptr = base + f"outside_corpus/{j}"
        sources = {a["source"] for a in item["anchors"]}
        _require(item["disposition"] == "outside_corpus_no_edge" and sources and sources <= units.keys(), ptr)
        src = next(iter(sources)) if len(sources) == 1 else ""
        rows[CENTRAL, ptr] = _row("historical", "outside corpus: " + item["assessment"], src)


def _case_review(i, base, audit, rows):
    if not audit:
        return
    note = "bounded case-law audit; not a legal absence finding"
    if "excluded_or_pending_candidates_count" in audit:
        note += "; aggregate only, no individual candidate records supplied"
    rows[i, base] = _row("review", note)
    for key in ("query_audit", "query_audit_summary", "queries"):
        for j, _ in enumerate(audit.get(key, [])):
            rows[i, f"{base}/{key}/{j}"] = _row("review", "bounded case-law query outcome")
    for key in ("exclusions", "excluded_or_pending_candidates", "unresolved_targets"):
        for j, item in enumerate(audit.get(key, [])):
            state = item.get("status") or item.get("verification_status") or ""
            if state == "verified_and_emitted":
                status, why = "review", "already emitted; audit entry only"
            elif ("pending" in state or key == "unresolved_targets" or
                  "pending candidate" in (item.get('rationale') or item.get('exclusion_reason') or '').lower()):
                status, why = "open", "pending case-law assessment; source disposition preserved: " + state
            else:
                status, why = "historical", "excluded from the recorded case-law assessment"
            target = item.get("candidate_target") or ""
            candidates = item.get('candidate_target_provisions', [])
            if status=='open' and not target and len(candidates)==1:
                target=candidates[0]
            if " / " in target:
                target = ""  # do not collapse two candidate units into one address
            rows[i, f"{base}/{key}/{j}"] = _row(status, why, dst=target)


def _instrument_audits(d, rows):
    for i, graph in enumerate(d[:CENTRAL]):
        meta = graph["metadata"]
        for base, block in (("", graph), ("/metadata", meta)):
            for j, entry in enumerate(block.get("intentional_absences", [])):
                source = ""
                if isinstance(entry, dict):
                    source = entry.get("source_id") or entry.get("source") or entry.get("node_id") or ""
                rows[i, f"{base}/intentional_absences/{j}"] = _row(
                    "review", "intentional absence in this mapping only", source)
        for j, item in enumerate(graph.get("unresolved_article_level_references", [])):
            rows[i, f"/unresolved_article_level_references/{j}"] = _row(
                "open", item["status"], item["source"])
        for j, reason in enumerate(graph.get("cross_document_scope_limits", [])):
            rows[i, f"/cross_document_scope_limits/{j}"] = _row("review", reason)
        if "repair_audit" in meta:
            source, target, _ = meta["repair_audit"]["excluded_invalid_edge_key"]
            rows[i, "/metadata/repair_audit"] = _row(
                "historical", "QA candidate excluded: invalid endpoint", source, target)
        _case_review(i, "/metadata/case_law_research", meta.get("case_law_research"), rows)
        _case_review(i, "/case_law_research_result", graph.get("case_law_research_result"), rows)
        for name in ("case_law", "judgments"):
            for j, case in enumerate(graph.get(name, [])):
                _case_review(i, f"/{name}/{j}/search_audit", case.get("search_audit"), rows)


def classify(d, m):
    """Return one disposition per source occurrence. Fail closed on registry drift."""
    try:
        _require(len(d) == len(m) == 12, "snapshot shape")
        central = d[CENTRAL]
        registry = _registry(central, m)
        rows = {}
        _pairs(central, registry, rows)
        units = _index_units(d)
        _check_endpoints(central, registry, units)
        _selected(central, rows, units)
        _producer(d, units, rows)
        _audit(central, units, rows)
        _instrument_audits(d, rows)
        return rows
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"Malformed cross-document snapshot: {exc}") from exc
