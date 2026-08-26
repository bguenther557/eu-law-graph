---
title: "Commission Implementing Regulation (EU) 2025/2392 of 28 November 2025 on the technical description of the categories of important and critical products with digital elements pursuant to Regulation (EU) 2024/2847 of the European Parliament and of the Council"
celex: "32025R2392"
schema: "akn4eu/legal-mapping@1.0.0"
contract_profile: native_full
producer: eu-legal-to-json@3.7.1
status: reviewed
---

# Commission Implementing Regulation (EU) 2025/2392 of 28 November 2025 on the technical description of the categories of important and critical products with digital elements pursuant to Regulation (EU) 2024/2847 of the European Parliament and of the Council

## AKN4EU 4.2 Compliance Summary

- Native-full mapping; CELEX: `32025R2392`; ELI: <http://data.europa.eu/eli/reg_impl/2025/2392/oj>.
- Verified source structure: 9 recitals, 5 article paragraphs, 26 annex points, 1 preamble legal-basis node.
- The direct-PDF extraction has a known Recital-8 footnote-placement artifact; the curated Layer-2 text is retained for node text and the anomaly is recorded in metadata.

## Relation Counts

- Canonical internal edges: 17
- By relation: `{"provides_guidance_for": 14, "refines": 3}`
- Case-law edges: 0; bounded EU and German discovery is recorded and non-exhaustive.

## Consistency Check

All native-full structural, endpoint, evidence-quote, confidence, reasoning-uniqueness and projection checks passed.

## Source Attribution and Reuse Notice

No content in this artifact was retrieved through LexAPI or Open Legal Data. The repository licence covers only original selection, structure and analysis. It does not relicense third-party source material or provider-specific enrichment.

## Intentional Absences

- Recital 9 is retained without a canonical relation because it records procedural committee opinion rather than an internal operative connection.

## Mapping (JSON)

```json
{
  "schema": "akn4eu/legal-mapping@1.0.0",
  "contract_profile": "native_full",
  "producer": {
    "name": "eu-legal-to-json",
    "version": "3.7.1"
  },
  "ontology": {
    "version": "aura-legal-ontology@1.3.0-review-integrated"
  },
  "target_schema_contract": {
    "version": "0.2.0"
  },
  "metadata": {
    "celex": "32025R2392",
    "eli": "http://data.europa.eu/eli/reg_impl/2025/2392/oj",
    "title": "Commission Implementing Regulation (EU) 2025/2392 of 28 November 2025 on the technical description of the categories of important and critical products with digital elements pursuant to Regulation (EU) 2024/2847 of the European Parliament and of the Council",
    "producer_version": "3.7.1",
    "ontology_version": "aura-legal-ontology@1.3.0-review-integrated",
    "target_schema_contract_version": "0.2.0",
    "official_source": {
      "drive_pdf_id": "1OAgUJdCkjHmxhfPEqj1oMe-YnP_3Qxup",
      "drive_layer2_id": "1xsNLiFdYtdy1tJRi0I6Y4dKYpCPpZMP8",
      "official_url": "http://data.europa.eu/eli/reg_impl/2025/2392/oj",
      "source_pdf_sha256": "fac0a59b6cad2f1c7878c561e066b0d47514fb7fc2dcb708cdd1285073aecdf3",
      "layer2_sha256": "b1b0444b0ece72d11f580bf5ae44c37e33f8b00a4970d69a06c890ab3fb5797e"
    },
    "source_extraction": {
      "pages": 11,
      "direct_text_chars": 35091,
      "verified_structure": {
        "recitals": 9,
        "article_paragraphs": 5,
        "annex_points": 26,
        "preamble_legal_basis_nodes": 1
      },
      "known_extraction_artifact": "Recital 8 linear extraction contains a page-footnote insertion; curated source text is retained and independently cross-checked during QA.",
      "preamble_legal_basis_provenance": {
        "official_source_url": "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32025R2392",
        "official_source_locator": "Preamble legal-basis paragraph immediately before 'Whereas:'",
        "quote_sha256": "9ef18de8fcebfe989b54930ab4f5b9d4984a04cf89937ba71df4b54d1b4b3ee0"
      }
    },
    "akn4eu_document_type_uri": "http://publications.europa.eu/resource/authority/resource-type/REG",
    "akn4eu_filename_leg": "32025R2392_EN",
    "akn4eu_filename_xml": "32025R2392_EN.xml",
    "source_attributions": {
      "schema": "eu-legal-to-json/source-attribution@1.0",
      "records": []
    },
    "document_content_attribution_ids": [],
    "case_law_research": {
      "searched_at": "2026-08-26T05:48:00Z",
      "cutoff_date": "2026-08-26",
      "sources": [
        "lexapi",
        "open_legal_data"
      ],
      "query_audit": [
        {
          "source": "lexapi",
          "method": "cited_by",
          "result_count": 0
        },
        {
          "source": "lexapi",
          "method": "lex_search",
          "query": "2025/2392",
          "result_count": 0
        },
        {
          "source": "lexapi",
          "method": "lex_search",
          "query": "technical description important critical products digital elements",
          "result_count": 0
        },
        {
          "source": "lexapi",
          "method": "semantic_case_law",
          "result_count": 5,
          "outcome": "all below provider low-confidence hint and non-material; no candidate retained"
        },
        {
          "source": "open_legal_data",
          "method": "search",
          "query": "2025/2392 Cyber Resilience Act",
          "result_count": 0
        },
        {
          "source": "open_legal_data",
          "method": "search",
          "query": "Technische Beschreibung wichtige kritische Produkte digitale Elemente Cyberresilienz",
          "result_count": 0
        }
      ],
      "lexapi_scope": {
        "pages_fetched": 2,
        "citation_offset_end": 0,
        "partial": false,
        "limitations": [
          "Semantic results were non-material and below the provider low-confidence hint."
        ]
      },
      "open_legal_data_scope": {
        "pages_checked": [
          1,
          1
        ],
        "limitations": [
          "Two bounded searches returned no result; not exhaustive."
        ]
      },
      "candidate_count": 0,
      "verified_case_count": 0,
      "emitted_edge_count": 0,
      "unresolved_targets": [],
      "excluded_or_pending_candidates": [],
      "non_exhaustive": true
    },
    "consistency_check": {
      "status": "pass",
      "endpoint_integrity": "pass",
      "quote_fidelity": "pass",
      "semantic_tuple_uniqueness": "pass",
      "reasoning_target_coherence": "pass",
      "cross_edge_reasoning_duplicate": "pass",
      "template_detection": "pass",
      "confidence_gate": "pass",
      "family_contract_0_2_0": "pass",
      "structural_gate": "pass"
    },
    "qa": {
      "mapping_wave_capacity": 8,
      "qa_rounds_required": 2,
      "repair_cycles_used": 2,
      "status": "pass",
      "round_1_summary": "Eight independent partitions reviewed the 17-edge candidate. Two Recital-6 edges were removed because their asserted conformity consequence belongs to the CRA rather than this Regulation's operative provisions; a Recital-5-to-Article-2(1) guidance edge was added with dual exact quotes.",
      "round_2_summary": "Eight independent partitions reviewed the repaired 16-edge graph. They confirmed all retained edges and the Recital-6 absence; the Recital-5 review found one additional high-confidence Article-2(2) guidance edge because the recital expressly covers Annex IV as well as Annex III.",
      "re_qa_summary": "An independent delta-scoped re-QA accepted the added Recital-5-to-Article-2(2) edge. It confirmed exact dual quotes, valid family/mode, non-duplicative reasoning, and no unrelated canonical or projection drift.",
      "qa_round_1_sha256": "bb317e67ce29fa39ad09b7510abdcbbb54e48687dea72800868361e8fe546d26",
      "qa_round_2_sha256": "adadee39749afab4ba08993eb1900d520422d57fe8e8355ce2fbd18439cf9425",
      "re_qa_sha256": "a873311657be4e7630590315f697cdc5ea67ace48161431df2de9ac2879a7193"
    }
  },
  "recitals": [
    {
      "id": "recital-1",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-1",
      "title": "Recital 1",
      "text": "Regulation (EU) 2024/2847 lays down rules on the cybersecurity of products with digital elements. In particular, Annex III to that Regulation sets out categories of important products with digital elements that, when placed on the market, are subject to conformity assessment procedures that are stricter than those applicable to other products with digital elements. Annex IV to Regulation (EU) 2024/2847 sets out categories of critical products with digital elements for which manufacturers could be required to obtain a European cybersecurity certificate under a European cybersecurity certification scheme pursuant to Regulation (EU) 2019/881 of the European Parliament and of the Council (2) or which would be subject to mandatory third-party conformity assessment, when placed on the market.",
      "outbound_relations": [
        {
          "edge_id": "recital-1__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-1",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 1 identifies the Annex III important-product categories and their stricter assessment context; Article 2(1) makes Annex I the Regulation’s technical-description instrument for precisely those classes.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-1__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-1",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 1 supplies the critical-product and certification context for the Annex IV categories that Article 2(2) operationalises through Annex II technical descriptions.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ],
      "inbound_relations": []
    },
    {
      "id": "recital-2",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-2",
      "title": "Recital 2",
      "text": "Pursuant to Article 7(1) and Article 8(1) of Regulation (EU) 2024/2847, the core functionality of a product with digital elements determines whether that product with digital elements meets the technical description of a category of important or critical products with digital elements and therefore the applicable conformity assessment procedures.",
      "outbound_relations": [
        {
          "edge_id": "recital-2__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-2",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 2 states the core-functionality test that explains how a product is assessed against the Annex I descriptions to which Article 2(1) gives legal effect.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-2__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-2",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "The same core-functionality criterion directs the classification of critical products under the Annex II descriptions adopted by Article 2(2).",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ],
      "inbound_relations": []
    },
    {
      "id": "recital-3",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-3",
      "title": "Recital 3",
      "text": "When developing a product with digital elements, and in order to achieve their desired set of functionalities, manufacturers typically integrate into their own products with digital elements other components which are also products with digital elements and that can meet the technical description of a category of important or critical products. Pursuant to Regulation (EU) 2024/2847, a product with digital elements is subject to the conformity assessment procedures applicable to important or critical products with digital elements, if that product as a whole is an important or critical product as set out in Annexes III and IV to that Regulation. For example, integrating an embedded browser as a component of a news app for use in smartphones does not in itself render the news app subject to the conformity assessment procedure applicable to products with digital elements that have the core functionality of ‘standalone and embedded browsers’. Nonetheless, in accordance with Regulation (EU) 2024/2847, the manufacturer needs to ensure that the product with digital elements as a whole meets the essential cybersecurity requirements. Therefore, the manufacturer needs to evaluate the security of the whole product, considering, as appropriate, the security of the components or functionalities that are integrated into it. For example, in order for the manufacturer of a news app to demonstrate that its product with digital elements is in conformity with Regulation (EU) 2024/2847, that manufacturer is to demonstrate that the news app as a whole satisfies the applicable requirements, considering, as appropriate, the security of the embedded browser that is integrated into its app.",
      "outbound_relations": [
        {
          "edge_id": "recital-3__annex-I-class-I-point-2__provides_guidance_for",
          "source": "recital-3",
          "target": "annex-I-class-I-point-2",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 3 gives a component-integration boundary for the browser category: the Annex I point remains relevant to embedded-browser functionality without automatically classifying the host application.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ],
      "inbound_relations": []
    },
    {
      "id": "recital-4",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-4",
      "title": "Recital 4",
      "text": "The fact that a product with digital elements performs functions other than or additional to those detailed in the technical descriptions set out in this Regulation does not in itself mean that the product with digital elements does not have the core functionality of a product category set out in Annexes III and IV to Regulation (EU) 2024/2847. For example, products with digital elements that have the core functionality of ‘operating systems’ often include software that performs ancillary functions not included in the technical description of that product category, such as calculators or simple graphics editors. Products with digital elements often also incorporate components that have the functionality of another important or critical product with digital elements, such as an operating system integrating browser functionality, or a router integrating firewall functionality. This, however, does not in itself mean that such products with digital elements do not have the core functionality of ‘operating systems’ or ‘routers, modems intended for the connection to the internet, and switches’, respectively.",
      "outbound_relations": [
        {
          "edge_id": "recital-4__annex-I-class-I-point-11__provides_guidance_for",
          "source": "recital-4",
          "target": "annex-I-class-I-point-11",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 4 explains that ancillary features do not displace an operating system’s core classification, guiding application of the Annex I operating-system description.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-4__annex-I-class-I-point-12__provides_guidance_for",
          "source": "recital-4",
          "target": "annex-I-class-I-point-12",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "The router-plus-firewall example in Recital 4 confirms that added functions do not alone remove a device from the Annex I router description.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ],
      "inbound_relations": []
    },
    {
      "id": "recital-5",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-5",
      "title": "Recital 5",
      "text": "On the other hand, a product with digital elements that has the ability to perform the functions of a product category set out in Annexes III and IV to Regulation (EU) 2024/2847 but whose core functionality itself is different from that of such product category is not to be considered to meet the technical description of that product category. For example, a security orchestration, automation and response (SOAR) software often has the ability to perform the functions of products with digital elements in the category of ‘security information and event management (SIEM) systems’, i.e. gather data, analyse it and present it as actionable information for security purposes. However, as its core functionality is not that of a SIEM, SOAR software are generally not to be considered to meet the technical description of ‘security information and event management (SIEM) systems’. Similarly, a smartphone typically integrates components that perform the functions of several product categories set out in Annexes III and IV to Regulation (EU) 2024/2847, such as an operating system or an integrated password manager. However, as a smartphone’s core functionality is not that of an operating system or of a password manager, it is generally not to be considered to meet the technical description of such product categories.",
      "outbound_relations": [
        {
          "edge_id": "recital-5__annex-I-class-I-point-7__provides_guidance_for",
          "source": "recital-5",
          "target": "annex-I-class-I-point-7",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 5 distinguishes SOAR capability from SIEM core functionality, providing a negative classification example for the Annex I SIEM description.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-5__annex-I-class-I-point-11__provides_guidance_for",
          "source": "recital-5",
          "target": "annex-I-class-I-point-11",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "The smartphone example in Recital 5 shows that integration of an operating-system component does not by itself satisfy the Annex I operating-system category.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-5__annex-I-class-I-point-3__provides_guidance_for",
          "source": "recital-5",
          "target": "annex-I-class-I-point-3",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 5 likewise separates a smartphone from the Annex I password-manager description even where it incorporates password-management components.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-5__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-5",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 5’s general core-functionality boundary guides use of the Article 2(1) Annex I descriptions: functional capability alone is insufficient for Annex III category classification.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-5__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-5",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Because Recital 5 expressly spans Annexes III and IV, its core-functionality boundary also guides Article 2(2): functional capability does not alone establish a critical-product classification under Annex II.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ],
      "inbound_relations": []
    },
    {
      "id": "recital-6",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-6",
      "title": "Recital 6",
      "text": "Pursuant to Article 13(2) and (3) of Regulation (EU) 2024/2847, manufacturers of products with digital elements are to implement the essential cybersecurity requirements set out in Part I of Annex I to Regulation (EU) 2024/2847 in a way that is proportionate to the risks of the product with digital elements, based on the intended purpose and reasonably foreseeable use as well as the conditions of use of the product with digital elements, taking into account the length of time the product is expected to be in use. In accordance with Article 13(2) and (3) of that Regulation, and irrespective of whether the product with digital elements is considered to be an important or critical product with digital elements, manufacturers are to carry out a comprehensive cybersecurity risk assessment and indicate how the essential cybersecurity requirements are implemented as informed by the risk assessment, including their testing and assurance. Where the core functionality of their product with digital elements meets the technical description of an important or critical product with digital elements, manufacturers are to demonstrate conformity following the specific conformity assessment procedures established by Article 32(2), (3), (4) and (5) of Regulation (EU) 2024/2847.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "recital-7",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-7",
      "title": "Recital 7",
      "text": "This Regulation includes examples of products with digital elements whose core functionality meets the technical description of certain important or critical products with digital elements. Such examples are provided for illustrative purposes only and are not an exhaustive list.",
      "outbound_relations": [
        {
          "edge_id": "recital-7__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-7",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 7 clarifies that examples embedded in the Annex I technical descriptions are illustrative rather than exhaustive, guiding interpretation of Article 2(1).",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-7__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-7",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "That illustrative-not-exhaustive instruction applies equally when Article 2(2) relies on Annex II category descriptions.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ],
      "inbound_relations": []
    },
    {
      "id": "recital-8",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-8",
      "title": "Recital 8",
      "text": "In order to provide legal certainty to manufacturers, the categories of products with digital elements that are tamper-resistant microprocessors, tamper-resistant microcontrollers, and smartcards and similar devices, including secure elements, should be distinguished on the basis of the level of resistance against potential exploitability of flaws or weaknesses for which they have been designed. AVA_VAN level is an extensively used and standardised way to express such a level of resistance. AVA_VAN levels are set out in the publicly available Common Criteria and Common Evaluation Methodology standards, which underlie existing certification frameworks widely adopted on the market, such as Commission Implementing Regulation (EU) 2024/482 (3). Implementing Regulation (EU) 2024/482 establishes a European cybersecurity certification scheme that can be used to certify a product at a specific assurance level. Drawing on global practices, Implementing Regulation (EU) 2024/482 foresees the possibility to issue certificates based on older versions of the standards until end of 2027. Hence, in the context of Regulation (EU) 2024/2847, it is appropriate to allow for AVA_VAN levels to be expressed by referring to either the latest version or older versions of those standards.",
      "outbound_relations": [
        {
          "edge_id": "recital-8__annex-I-class-II-point-3__refines",
          "source": "recital-8",
          "target": "annex-I-class-II-point-3",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "refines",
          "reasoning": "Recital 8 identifies AVA_VAN as the standardised expression of resistance levels, refining the Annex I Class II microprocessor requirement for AVA_VAN 2 or 3.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-8__annex-I-class-II-point-4__refines",
          "source": "recital-8",
          "target": "annex-I-class-II-point-4",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "refines",
          "reasoning": "The recital’s account of standardised AVA_VAN resistance levels makes the Class II microcontroller threshold in Annex I more precise.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-8__annex-II-point-3__refines",
          "source": "recital-8",
          "target": "annex-II-point-3",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "refines",
          "reasoning": "Recital 8 connects AVA_VAN to the Common Criteria and Common Evaluation Methodology, refining the Annex II secure-element threshold of at least AVA VAN.4.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ],
      "inbound_relations": []
    },
    {
      "id": "recital-9",
      "type": "recital",
      "canonical_ref": "celex:32025R2392:recital-9",
      "title": "Recital 9",
      "text": "The measures provided for in this Regulation are in accordance with the opinion of the Committee established by Article 62(1) of Regulation (EU) 2024/2847,",
      "outbound_relations": [],
      "inbound_relations": []
    }
  ],
  "article_paragraphs": [
    {
      "id": "article-1-paragraph-1",
      "type": "article_paragraph",
      "canonical_ref": "celex:32025R2392:article-1:paragraph-1",
      "title": "Article 1 paragraph 1",
      "text": "‘Common Criteria’ means the Common Criteria for Information Technology Security Evaluation as defined in Article 2(1) of Implementing Regulation (EU) 2024/482 or as set out in the standards referred to in Article 3(2), points (a) and (b), of that Implementing Regulation;",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "article-1-paragraph-2",
      "type": "article_paragraph",
      "canonical_ref": "celex:32025R2392:article-1:paragraph-2",
      "title": "Article 1 paragraph 2",
      "text": "‘Common Evaluation Methodology’ means the Common Methodology for Information Technology Security Evaluation as defined in Article 2(2) of Implementing Regulation (EU) 2024/482 or as set out in the standards referred to in Article 3(2), points (c) and (d), of that Implementing Regulation.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "article-2-paragraph-1",
      "type": "article_paragraph",
      "canonical_ref": "celex:32025R2392:article-2:paragraph-1",
      "title": "Article 2 paragraph 1",
      "text": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-1__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-1",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 1 identifies the Annex III important-product categories and their stricter assessment context; Article 2(1) makes Annex I the Regulation’s technical-description instrument for precisely those classes.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-2__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-2",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 2 states the core-functionality test that explains how a product is assessed against the Annex I descriptions to which Article 2(1) gives legal effect.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-5__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-5",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 5’s general core-functionality boundary guides use of the Article 2(1) Annex I descriptions: functional capability alone is insufficient for Annex III category classification.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-7__article-2-paragraph-1__provides_guidance_for",
          "source": "recital-7",
          "target": "article-2-paragraph-1",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 7 clarifies that examples embedded in the Annex I technical descriptions are illustrative rather than exhaustive, guiding interpretation of Article 2(1).",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "article-2-paragraph-2",
      "type": "article_paragraph",
      "canonical_ref": "celex:32025R2392:article-2:paragraph-2",
      "title": "Article 2 paragraph 2",
      "text": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-1__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-1",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 1 supplies the critical-product and certification context for the Annex IV categories that Article 2(2) operationalises through Annex II technical descriptions.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-2__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-2",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "The same core-functionality criterion directs the classification of critical products under the Annex II descriptions adopted by Article 2(2).",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-5__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-5",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "Because Recital 5 expressly spans Annexes III and IV, its core-functionality boundary also guides Article 2(2): functional capability does not alone establish a critical-product classification under Annex II.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-7__article-2-paragraph-2__provides_guidance_for",
          "source": "recital-7",
          "target": "article-2-paragraph-2",
          "source_type": "recital",
          "target_type": "article_paragraph",
          "relation": "provides_guidance_for",
          "reasoning": "That illustrative-not-exhaustive instruction applies equally when Article 2(2) relies on Annex II category descriptions.",
          "confidence": "high",
          "family": "recital_to_provision",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "article-3-paragraph-1",
      "type": "article_paragraph",
      "canonical_ref": "celex:32025R2392:article-3:paragraph-1",
      "title": "Article 3 paragraph 1",
      "text": "This Regulation shall enter into force on the twentieth day following that of its publication in the Official Journal of the European Union. This Regulation shall be binding in its entirety and directly applicable in all Member States. Done at Brussels, 28 November 2025. For the Commission The President Ursula VON DER LEYEN",
      "outbound_relations": [],
      "inbound_relations": []
    }
  ],
  "annex_points": [
    {
      "id": "annex-I-class-I-point-1",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-1",
      "title": "Identity management systems and privileged access management software and hardware, including authentication and access control readers, including biometric readers",
      "text": "Identity management systems are products with digital elements that provide mechanisms for authentication or authorisation and that may also provide mechanisms for the lifecycle management of identity credentials of natural persons, legal persons, devices or systems, such as identity registration, provisioning, maintenance, deregistration. These systems include access management systems that control access of natural persons, legal persons, devices or systems to digital resources or physical locations. Privileged access management software is an access management system that controls and monitors access rights to IT or OT systems and sensitive information within an organisation, including systems enforcing differentiated access control policies for privileged users. This category includes but is not limited to authentication and access control readers, biometric readers, single sign-on software, federated identity management software, one-time password software, hardware authentication devices such as transaction authentication number (TAN) generators, authentication software and multi-factor authentication software.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-2",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-2",
      "title": "Standalone and embedded browsers",
      "text": "Software products with digital elements that enable end users to access, render, and interact with web content and services hosted on servers that are connected to networks such as the Internet. They typically include a browser engine for interpreting and displaying content written in markup language (e.g. HTML), support for web protocols (e.g. HTTP, HTTPS), the ability to execute scripts and manage user inputs as well as storage of temporary or persistent data from websites (cookies). This category includes but is not limited to standalone applications that fulfil the functions of browsers, embedded browsers intended for integration into another system or application as well as browsers with AI agent integration.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-3__annex-I-class-I-point-2__provides_guidance_for",
          "source": "recital-3",
          "target": "annex-I-class-I-point-2",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 3 gives a component-integration boundary for the browser category: the Annex I point remains relevant to embedded-browser functionality without automatically classifying the host application.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "annex-I-class-I-point-3",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-3",
      "title": "Password managers",
      "text": "Products with digital elements that store passwords, locally on a device or on a remote server, including activities such as generation of passwords as well as password sharing and integration with local or third-party applications for usage of passwords. This category includes but is not limited to local password managers, password managers provided as browser extensions, enterprise password managers as well as hardware-based password managers.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-5__annex-I-class-I-point-3__provides_guidance_for",
          "source": "recital-5",
          "target": "annex-I-class-I-point-3",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 5 likewise separates a smartphone from the Annex I password-manager description even where it incorporates password-management components.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "annex-I-class-I-point-4",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-4",
      "title": "Software that searches for, removes, or quarantines malicious software",
      "text": "Software products with digital elements, typically referred to as antivirus or antimalware, that detect or search for malicious software or code on devices, or remove or quarantine such software or code, in order to maintain the integrity, confidentiality, or availability of such devices. In the context of this category of products, malicious software means software containing malicious features or capabilities that can cause harm directly or indirectly to the user and/or the computer system, such as viruses, worms, ransomware, spyware and trojans. This category includes but is not limited to software that detects or searches for malicious software in real-time or manually, rootkit detection and rescue disks with the core functionality of searching, removing or quarantining malicious software.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-5",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-5",
      "title": "Products with digital elements with the function of virtual private network (VPN)",
      "text": "Products with digital elements that establish an encrypted logical tunnel that is constructed from the system resources of a physical or virtual network. This category includes but is not limited to virtual private network clients, virtual private network servers and virtual private network gateways.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-6",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-6",
      "title": "Network management systems",
      "text": "Products with digital elements that manage connected network elements, such as servers, routers, switches, workstations, printers or mobile devices, by monitoring them and controlling their network operations and configuration. This category includes but is not limited to end-to-end management systems and dedicated configuration management systems, such as controllers for software-defined networking.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-7",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-7",
      "title": "Security information and event management (SIEM) systems",
      "text": "Products with digital elements that collect data from multiple sources, analyse and correlate that data and present it as actionable information for security-related purposes, such as threat and incident detection, forensic analysis or compliance purposes.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-5__annex-I-class-I-point-7__provides_guidance_for",
          "source": "recital-5",
          "target": "annex-I-class-I-point-7",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 5 distinguishes SOAR capability from SIEM core functionality, providing a negative classification example for the Annex I SIEM description.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "annex-I-class-I-point-8",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-8",
      "title": "Boot managers",
      "text": "Software products with digital elements that manage the process of initial system startup after power on/restart by initialising hardware, loading or transferring control to the operating system environment or system resources, and selecting boot options. This category includes but is not limited to UEFI firmware, single-stage and multi-stage boot loaders.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-9",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-9",
      "title": "Public key infrastructure and digital certificate issuance software",
      "text": "Products with digital elements used as part of a public key infrastructure (PKI) that manage the validation, creation, issuance, distribution, status publication, renewal or revocation of digital certificates, or the generation, storage, escrow, exchange, destruction or rotation of cryptographic keys associated with such digital certificates. This category includes but is not limited to key management systems, digital certificate management systems, online certificate status protocol responders and all-in-one PKI solutions.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-10",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-10",
      "title": "Physical and virtual network interfaces",
      "text": "Physical network interfaces are products with digital elements that directly connect a device to a network via an application programming interface (API) provided by the interface drivers, typically operating at the data link layer, and that feature hardware adapters to transmission media with corresponding firmware, typically operating at the physical and data link layer. Virtual network interfaces are products with digital elements that directly or indirectly connect a device to a network via an API that emulates that of drivers of physical network interfaces, typically operating at the data link layer. This category includes but is not limited to wired and wireless network interface cards, controllers and adapters, such as for Wi-Fi, Ethernet, IrDA, USB, Bluetooth, NearLink, Zigbee, or Fieldbus, as well as purely virtual standalone products, such as virtual network interface cards, container network interfaces and VPN interfaces.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-11",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-11",
      "title": "Operating systems",
      "text": "Software products with digital elements that provide an abstract interface of the underlying hardware and control the execution of software, and that may provide services such as computing resource management and configuration, scheduling, input-output control, managing data, and providing an interface through which applications interact with system resources and peripherals. This category includes but is not limited to real-time operating systems, general-purpose and special-purpose operating systems.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-4__annex-I-class-I-point-11__provides_guidance_for",
          "source": "recital-4",
          "target": "annex-I-class-I-point-11",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "Recital 4 explains that ancillary features do not displace an operating system’s core classification, guiding application of the Annex I operating-system description.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        },
        {
          "edge_id": "recital-5__annex-I-class-I-point-11__provides_guidance_for",
          "source": "recital-5",
          "target": "annex-I-class-I-point-11",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "The smartphone example in Recital 5 shows that integration of an operating-system component does not by itself satisfy the Annex I operating-system category.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "annex-I-class-I-point-12",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-12",
      "title": "Routers, modems intended for the connection to the internet, and switches",
      "text": "Routers are products with digital elements that establish and control the flow of data between different networks by selecting paths or routes using routing protocol mechanisms and algorithms, typically operating at the network layer. This category includes but is not limited to wired and wireless routers, virtual routers and routers with or without modems. Modems intended for the connection to the Internet are hardware products with digital elements that use digital modulation and demodulation techniques to convert analogue signals from and to digital signals for IP-based communication. This category includes but is not limited to fibre modems, Digital Subscriber Line (DSL) modems, cable (DOCSIS) modems, satellite modems and cellular modems. Switches are products with digital elements that provide connectivity between networked devices through packet forwarding mechanisms and that have a management plane, typically implemented at the data link or network layer. This category includes but is not limited to managed switches, smart switches, multilayer switches, virtual security switches, programmable switches for software-defined networking and bridges such as wireless access points.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-4__annex-I-class-I-point-12__provides_guidance_for",
          "source": "recital-4",
          "target": "annex-I-class-I-point-12",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "provides_guidance_for",
          "reasoning": "The router-plus-firewall example in Recital 4 confirms that added functions do not alone remove a device from the Annex I router description.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "annex-I-class-I-point-13",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-13",
      "title": "Microprocessors with security-related functionalities",
      "text": "Products with digital elements that are integrated circuits that carry out central processing functions relying on external memory and peripherals, including microcode and other low-level firmware. They additionally provide security-related functionalities, such as encryption, authentication, secure key storage, random number generation, trusted execution environment, or other hardware-based protection mechanisms, that aim to secure other products, networks or services beyond the microprocessor itself, such as secure boot chain, virtualization or secure communication interfaces.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-14",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-14",
      "title": "Microcontrollers with security-related functionalities",
      "text": "Products with digital elements that are integrated circuits that carry out central processing functions integrating memory allowing the microcontroller to be programmable and typically also other peripherals, including microcode and other low-level firmware. They additionally provide security-related functionalities, such as encryption, authentication, secure key storage, random number generation, trusted execution environment, or other hardware-based protection mechanisms, that aim to secure other products, networks or services beyond the microcontroller itself, such as secure boot chain, virtualization or secure communication interfaces.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-15",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-15",
      "title": "Application specific integrated circuits (ASIC) and field-programmable gate arrays (FPGA) with security-related functionalities",
      "text": "Application specific integrated circuits (ASIC) with security-related functionalities are products with digital elements that are integrated circuits, fully or partially custom-designed to perform a specific function or implement a specific application, including microcode and other low-level firmware. They additionally provide security-related functionalities, such as encryption, authentication, secure key storage, random number generation, trusted execution environment, or other hardware-based protection mechanisms, that aim to secure other products, networks or services beyond the ASIC itself, such as secure boot chain, virtualization or secure communication interfaces. Field-programmable gate arrays (FPGA) with security-related functionalities are products with digital elements that are integrated circuits characterized by a matrix of configurable logic blocks designed to be reprogrammable after manufacturing to perform a specific function or implement a specific application, including microcode and other low-level firmware. They additionally provide security-related functionalities, such as encryption, authentication, secure key storage, random number generation, trusted execution environment, or other hardware-based protection mechanisms, that aim to secure other products, networks or services beyond the FPGA itself, such as secure boot chain, virtualization or secure communication interfaces.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-16",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-16",
      "title": "Smart home general purpose virtual assistants",
      "text": "Products with digital elements that communicate on the public Internet, whether directly or via other equipment, that process demands, tasks or questions based on natural language prompts, such as through audio or written input, and that, based on those demands, tasks or questions, provide access to other services or control the functions of connected devices in residential settings. This category includes but is not limited to smart speakers with an integrated virtual assistant, and standalone virtual assistants that meet this description.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-17",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-17",
      "title": "Smart home products with security functionalities, including smart door locks, security cameras, baby monitoring systems and alarm systems",
      "text": "Products with digital elements that protect the physical security of consumers in a residential setting and which can be controlled or managed remotely from other systems, as well as hardware and software that centrally control such products. This category includes but is not limited to smart door locking devices, baby monitoring systems, alarm systems and home security cameras.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-18",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-18",
      "title": "Internet connected toys covered by Directive 2009/48/EC of the European Parliament and of the Council (1) that have social interactive features (e.g. speaking or filming) or that have location tracking features",
      "text": "Internet connected toys that have social interactive features are products with digital elements that are covered by Directive 2009/48/EC, that communicate on the public Internet, whether directly or via any other equipment, and that have embedded technologies that enable inbound and outbound communication, such as keyboard, microphone, speaker or camera. Internet connected toys that have location tracking features are products with digital elements that are covered by Directive 2009/48/EC, that communicate on the public Internet, whether directly or via any other equipment, and that have technologies that enable tracking or inferring of the geographical location of the toy or its user. Where the toy merely detects the proximity of the user or of other toys by using sensing technologies, the toy is not to be considered to have location tracking features.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-I-point-19",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-I-point-19",
      "title": "Personal wearable products to be worn or placed on a human body that have a health monitoring (such as tracking) purpose and to which Regulation (EU) 2017/745 (2) or (EU) 2017/746 of the European Parliament and of the Council (3) do not apply, or personal wearable products that are intended for the use by and for children",
      "text": "Personal wearable products to be worn or placed on a human body that have a health monitoring purpose are products with digital elements that are worn on the body directly or via clothing or accessories and that can, regularly or continuously, sense and further process information, including body metrics, relevant to the user’s health, excluding products that fall within the scope of Regulation (EU) 2017/745 or of Regulation (EU) 2017/746. This category includes but is not limited to fitness trackers, smartwatches, smart jewellery, smart clothing and sports apparel that meet this description. Personal wearable products that are intended for the use by and for children are products with digital elements which can be worn or placed on the body, directly or via clothing or accessories, of individuals under the age of 14. This category includes but is not limited to child safety wearables.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-II-point-1",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-II-point-1",
      "title": "Hypervisors and container runtime systems that support virtualised execution of operating systems and similar environments",
      "text": "Hypervisors are software products with digital elements that abstract and/or allocate computing resources and enable the execution, management and orchestration of virtual machines that are logically separated from each other and/or from the physical hardware. Hypervisors may run directly on hardware (bare metal), on top of an operating system, or within another virtual machine (nested virtualisation). In the context of this category of products, a virtual machine is a software-defined logical separation of a computing environment, which includes a virtualised set of hardware resources (e.g. CPU, memory, storage, network interfaces) and typically hosts its own operating system. This category includes but is not limited to type 1 hypervisors (bare metal), type 2 hypervisors (hosted on an operating system) and hybrid hypervisors. Container runtime systems are software products with digital elements that manage the execution and lifecycle of containers running on a single host operating system as isolated processes, allocating resources and allowing the management and orchestration of individual containers. In the context of this category of products, a container is a software-based execution environment that encapsulates one or more software components and their dependencies in a single package, enabling it to run independently and consistently.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-II-point-2",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-II-point-2",
      "title": "Firewalls, intrusion detection and prevention systems",
      "text": "Firewalls are products with digital elements that protect a connected network or system from unauthorized access by monitoring and restricting data communication traffic to and from that network. This category includes but is not limited to network firewalls and application firewalls such as web application firewalls or filters and anti-spam gateways. Intrusion detection systems are products with digital elements that monitor traffic once it has entered the network environment for suspicious activity and detect or identify that an intrusion has been attempted, is occurring, or has occurred on a connected network or system. This category includes but is not limited to network-based intrusion detection systems and host-based intrusion detection systems. Intrusion prevention systems are products with digital elements composed of an intrusion detection system that actively responds to an intrusion to a connected network or system. This category includes but is not limited to network-based intrusion prevention systems and host-based intrusion prevention systems.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-I-class-II-point-3",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-II-point-3",
      "title": "Tamper-resistant microprocessors",
      "text": "Products with digital elements that are microprocessors with security-related functionalities referred to in Table ‘Class I’, point 13, of this Annex, including tamper evidence, resistance or response, and which additionally are designed to provide protection of AVA_VAN level 2 or 3, as set out in the Common Criteria and the Common Evaluation Methodology.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-8__annex-I-class-II-point-3__refines",
          "source": "recital-8",
          "target": "annex-I-class-II-point-3",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "refines",
          "reasoning": "Recital 8 identifies AVA_VAN as the standardised expression of resistance levels, refining the Annex I Class II microprocessor requirement for AVA_VAN 2 or 3.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "annex-I-class-II-point-4",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-I-class-II-point-4",
      "title": "Tamper-resistant microcontrollers",
      "text": "Products with digital elements that are microcontrollers with security-related functionalities referred to in Table ‘Class I’, point 14, of this Annex, including tamper evidence, resistance or response, and which additionally are designed to provide protection of AVA_VAN level 2 or 3, as set out in the Common Criteria and the Common Evaluation Methodology.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-8__annex-I-class-II-point-4__refines",
          "source": "recital-8",
          "target": "annex-I-class-II-point-4",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "refines",
          "reasoning": "The recital’s account of standardised AVA_VAN resistance levels makes the Class II microcontroller threshold in Annex I more precise.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    },
    {
      "id": "annex-II-point-1",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-II-point-1",
      "title": "Hardware Devices with Security Boxes",
      "text": "Hardware products with digital elements that securely store, process, or manage sensitive data or perform cryptographic operations, and that consist of multiple discrete components, incorporating a hardware physical envelope providing tamper evidence, resistance or response as countermeasures against physical attacks. This category includes but is not limited to physical payment terminals, hardware security modules that generate and manage cryptographic elements, and tachographs that meet the above description.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-II-point-2",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-II-point-2",
      "title": "Smart meter gateways within smart metering systems as defined in Article 2(23) of Directive (EU) 2019/944 of the European Parliament and of the Council (1) and other devices for advanced security purposes, including for secure cryptoprocessing",
      "text": "Smart meter gateways are products with digital elements that control communication between components in or connected to smart metering systems as defined in Article 2(23) of Directive (EU) 2019/944, and authorised third parties, such as utility providers. Smart meter gateways collect, process and store meter or personal data, protect data and information flows by supporting specific cryptographic needs, such as encryption and decryption of data, incorporate firewalling functionalities and provide the means to control other devices. This category includes but is not limited to smart meter gateways related to smart metering systems measuring electricity as defined in Article 2(23) of Directive (EU) 2019/944. It may also include smart meter gateways used in other smart metering systems measuring consumption of other sources of energy such as gas or heat, provided that the gateway meets this description.",
      "outbound_relations": [],
      "inbound_relations": []
    },
    {
      "id": "annex-II-point-3",
      "type": "annex_point",
      "canonical_ref": "celex:32025R2392:annex-II-point-3",
      "title": "Smartcards or similar devices, including secure elements",
      "text": "Secure elements are microcontrollers or microprocessors with security-related functionalities, including tamper evidence, resistance or response. They typically store, process, or manage cryptographic operations or sensitive data, such as identity credentials or payment credentials. Secure elements are designed to provide protection of at least AVA VAN.4, as set out in the Common Criteria or the Common Evaluation Methodology. They can be discrete silicon _ or can be integrated into systems on chip (SoC). Secure elements can incorporate an application environment or an operating system, and can include one or more applications. This category includes but is not limited to Trusted Platform Modules (TPMs) and embedded Universal Integrated Circuit Card (UICC). Smartcards or similar devices are secure elements integrated into a carrier material, such as plastic or wood, in the shape of a card, or secure elements integrated into carrier materials taking other shapes. This category includes but is not limited to identity and travel documents, qualified signature cards, replaceable UICCs, physical payment cards, physical access cards, digital tachograph cards or wrist bands with integrated payment secure elements.",
      "outbound_relations": [],
      "inbound_relations": [
        {
          "edge_id": "recital-8__annex-II-point-3__refines",
          "source": "recital-8",
          "target": "annex-II-point-3",
          "source_type": "recital",
          "target_type": "annex_point",
          "relation": "refines",
          "reasoning": "Recital 8 connects AVA_VAN to the Common Criteria and Common Evaluation Methodology, refining the Annex II secure-element threshold of at least AVA VAN.4.",
          "confidence": "high",
          "family": "recital_to_annex",
          "scope": "intra_expression",
          "assertion_mode": "explicit_recital",
          "directionality": "directed",
          "legal_effect": "interpretive",
          "status": "accepted"
        }
      ]
    }
  ],
  "case_law": [],
  "canonical_edges": [
    {
      "edge_id": "recital-1__article-2-paragraph-1__provides_guidance_for",
      "source": "recital-1",
      "target": "article-2-paragraph-1",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 1 identifies the Annex III important-product categories and their stricter assessment context; Article 2(1) makes Annex I the Regulation’s technical-description instrument for precisely those classes.",
      "source_quote": "Annex III to that Regulation sets out categories of important products with digital elements that, when placed on the market, are subject to conformity assessment procedures that are stricter than those applicable to other products with digital elements.",
      "target_quote": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-1",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-1",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-1",
          "canonical_ref": "celex:32025R2392:recital-1",
          "quote_verbatim": "Annex III to that Regulation sets out categories of important products with digital elements that, when placed on the market, are subject to conformity assessment procedures that are stricter than those applicable to other products with digital elements.",
          "quote_sha256": "05111c092361e4117b9adcadefa16ff4a84f30a1b37bbed6b480d388740d7277",
          "char_start": 113,
          "char_end": 367,
          "source_pinpoint": "Recital 1",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-1",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-1",
          "quote_verbatim": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
          "quote_sha256": "292d681be88f6480f2d608c08c601350d284661e5e8ad04e70e8fdf5ee6afb12",
          "char_start": 0,
          "char_end": 200,
          "source_pinpoint": "Article 2 paragraph 1",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "f5a0b91a3160ad4c5790d27d292169f7478d3667c57c0306a1c05d642ae97063"
    },
    {
      "edge_id": "recital-1__article-2-paragraph-2__provides_guidance_for",
      "source": "recital-1",
      "target": "article-2-paragraph-2",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 1 supplies the critical-product and certification context for the Annex IV categories that Article 2(2) operationalises through Annex II technical descriptions.",
      "source_quote": "Annex IV to Regulation (EU) 2024/2847 sets out categories of critical products with digital elements for which manufacturers could be required to obtain a European cybersecurity certificate",
      "target_quote": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-1",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-2",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-1",
          "canonical_ref": "celex:32025R2392:recital-1",
          "quote_verbatim": "Annex IV to Regulation (EU) 2024/2847 sets out categories of critical products with digital elements for which manufacturers could be required to obtain a European cybersecurity certificate",
          "quote_sha256": "ea0d9b8b1c0c7b2ba793f0bb2bc7816427fd67a2166eb7b5a06c7bc15c886b62",
          "char_start": 368,
          "char_end": 557,
          "source_pinpoint": "Recital 1",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-2",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-2",
          "quote_verbatim": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
          "quote_sha256": "2ea6bf7a151fbeeb59c0fbc589d43344c97a78aa7bd8c33276719d9d946ad0b9",
          "char_start": 0,
          "char_end": 181,
          "source_pinpoint": "Article 2 paragraph 2",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "6dd01aa82c3f930f888dcc523a7b52f39048bf8e0120bef0195133ef84b4115f"
    },
    {
      "edge_id": "recital-2__article-2-paragraph-1__provides_guidance_for",
      "source": "recital-2",
      "target": "article-2-paragraph-1",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 2 states the core-functionality test that explains how a product is assessed against the Annex I descriptions to which Article 2(1) gives legal effect.",
      "source_quote": "the core functionality of a product with digital elements determines whether that product with digital elements meets the technical description of a category of important or critical products with digital elements",
      "target_quote": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-2",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-1",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-2",
          "canonical_ref": "celex:32025R2392:recital-2",
          "quote_verbatim": "the core functionality of a product with digital elements determines whether that product with digital elements meets the technical description of a category of important or critical products with digital elements",
          "quote_sha256": "965c92fe92d1dc019dcdd3153fa64ca9a03ce25790454565613c2ba86685a5f6",
          "char_start": 72,
          "char_end": 285,
          "source_pinpoint": "Recital 2",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-1",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-1",
          "quote_verbatim": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
          "quote_sha256": "292d681be88f6480f2d608c08c601350d284661e5e8ad04e70e8fdf5ee6afb12",
          "char_start": 0,
          "char_end": 200,
          "source_pinpoint": "Article 2 paragraph 1",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "95e066e13ac617f399a815df780517381ee78805194c5942010f2326145f7035"
    },
    {
      "edge_id": "recital-2__article-2-paragraph-2__provides_guidance_for",
      "source": "recital-2",
      "target": "article-2-paragraph-2",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "The same core-functionality criterion directs the classification of critical products under the Annex II descriptions adopted by Article 2(2).",
      "source_quote": "the core functionality of a product with digital elements determines whether that product with digital elements meets the technical description of a category of important or critical products with digital elements",
      "target_quote": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-2",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-2",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-2",
          "canonical_ref": "celex:32025R2392:recital-2",
          "quote_verbatim": "the core functionality of a product with digital elements determines whether that product with digital elements meets the technical description of a category of important or critical products with digital elements",
          "quote_sha256": "965c92fe92d1dc019dcdd3153fa64ca9a03ce25790454565613c2ba86685a5f6",
          "char_start": 72,
          "char_end": 285,
          "source_pinpoint": "Recital 2",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-2",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-2",
          "quote_verbatim": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
          "quote_sha256": "2ea6bf7a151fbeeb59c0fbc589d43344c97a78aa7bd8c33276719d9d946ad0b9",
          "char_start": 0,
          "char_end": 181,
          "source_pinpoint": "Article 2 paragraph 2",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "a8f18a670acee764a5546eaa0ce2605184405803a2ca9273e964431f80e7bf24"
    },
    {
      "edge_id": "recital-3__annex-I-class-I-point-2__provides_guidance_for",
      "source": "recital-3",
      "target": "annex-I-class-I-point-2",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 3 gives a component-integration boundary for the browser category: the Annex I point remains relevant to embedded-browser functionality without automatically classifying the host application.",
      "source_quote": "integrating an embedded browser as a component of a news app for use in smartphones does not in itself render the news app subject to the conformity assessment procedure applicable to products with digital elements that have the core functionality of ‘standalone and embedded browsers’.",
      "target_quote": "This category includes but is not limited to standalone applications that fulfil the functions of browsers, embedded browsers intended for integration into another system or application",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-3",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-I-point-2",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-3",
          "canonical_ref": "celex:32025R2392:recital-3",
          "quote_verbatim": "integrating an embedded browser as a component of a news app for use in smartphones does not in itself render the news app subject to the conformity assessment procedure applicable to products with digital elements that have the core functionality of ‘standalone and embedded browsers’.",
          "quote_sha256": "1e3f112f363a48efb507c77534727e9e5234038c794faf6ccc936a00b6f8d180",
          "char_start": 666,
          "char_end": 952,
          "source_pinpoint": "Recital 3",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-I-point-2",
          "canonical_ref": "celex:32025R2392:annex-I-class-I-point-2",
          "quote_verbatim": "This category includes but is not limited to standalone applications that fulfil the functions of browsers, embedded browsers intended for integration into another system or application",
          "quote_sha256": "af8285e31fd56ccd234c2ab1ace84ced5116b2a23de895445681d056362118a3",
          "char_start": 491,
          "char_end": 676,
          "source_pinpoint": "Standalone and embedded browsers",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "4cbd7635437b45a8fabfdffdf09f7fce49ab2b80d555550b8f5d48f7b8f856b2"
    },
    {
      "edge_id": "recital-4__annex-I-class-I-point-11__provides_guidance_for",
      "source": "recital-4",
      "target": "annex-I-class-I-point-11",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 4 explains that ancillary features do not displace an operating system’s core classification, guiding application of the Annex I operating-system description.",
      "source_quote": "products with digital elements that have the core functionality of ‘operating systems’ often include software that performs ancillary functions not included in the technical description of that product category",
      "target_quote": "Software products with digital elements that provide an abstract interface of the underlying hardware and control the execution of software",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-4",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-I-point-11",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-4",
          "canonical_ref": "celex:32025R2392:recital-4",
          "quote_verbatim": "products with digital elements that have the core functionality of ‘operating systems’ often include software that performs ancillary functions not included in the technical description of that product category",
          "quote_sha256": "17207f1e611742a72c89cdbfe36c28f88d0b4bd9da6aedbd5997b8dd8a24e1e3",
          "char_start": 360,
          "char_end": 570,
          "source_pinpoint": "Recital 4",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-I-point-11",
          "canonical_ref": "celex:32025R2392:annex-I-class-I-point-11",
          "quote_verbatim": "Software products with digital elements that provide an abstract interface of the underlying hardware and control the execution of software",
          "quote_sha256": "470578b8f0cc5f070747db679013d910221d5943083c050c666d0d7696a32c66",
          "char_start": 0,
          "char_end": 139,
          "source_pinpoint": "Operating systems",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "ba5c05fd1ed5c9f7836542264cba5b7e8d9ee910448c2b5f002efc5329e8e8ee"
    },
    {
      "edge_id": "recital-4__annex-I-class-I-point-12__provides_guidance_for",
      "source": "recital-4",
      "target": "annex-I-class-I-point-12",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "provides_guidance_for",
      "reasoning": "The router-plus-firewall example in Recital 4 confirms that added functions do not alone remove a device from the Annex I router description.",
      "source_quote": "a router integrating firewall functionality. This, however, does not in itself mean that such products with digital elements do not have the core functionality of ‘operating systems’ or ‘routers, modems intended for the connection to the internet, and switches’",
      "target_quote": "Routers are products with digital elements that establish and control the flow of data between different networks by selecting paths or routes",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-4",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-I-point-12",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-4",
          "canonical_ref": "celex:32025R2392:recital-4",
          "quote_verbatim": "a router integrating firewall functionality. This, however, does not in itself mean that such products with digital elements do not have the core functionality of ‘operating systems’ or ‘routers, modems intended for the connection to the internet, and switches’",
          "quote_sha256": "ee0ffdccd7cf018c29fa001eeb5a9c8f53570b5db8dff0a8a4f02854897007ae",
          "char_start": 843,
          "char_end": 1104,
          "source_pinpoint": "Recital 4",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-I-point-12",
          "canonical_ref": "celex:32025R2392:annex-I-class-I-point-12",
          "quote_verbatim": "Routers are products with digital elements that establish and control the flow of data between different networks by selecting paths or routes",
          "quote_sha256": "24201b41cee39ed16ae7eaf388d1452131b64398acba0eeea89146a023e955cf",
          "char_start": 0,
          "char_end": 142,
          "source_pinpoint": "Routers, modems intended for the connection to the internet, and switches",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "41962aea1b1982117b00943575db98260e5b0e4f31618f784c1e50c4093e78b0"
    },
    {
      "edge_id": "recital-5__annex-I-class-I-point-7__provides_guidance_for",
      "source": "recital-5",
      "target": "annex-I-class-I-point-7",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 5 distinguishes SOAR capability from SIEM core functionality, providing a negative classification example for the Annex I SIEM description.",
      "source_quote": "as its core functionality is not that of a SIEM, SOAR software are generally not to be considered to meet the technical description of ‘security information and event management (SIEM) systems’.",
      "target_quote": "Products with digital elements that collect data from multiple sources, analyse and correlate that data and present it as actionable information for security-related purposes",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-5",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-I-point-7",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-5",
          "canonical_ref": "celex:32025R2392:recital-5",
          "quote_verbatim": "as its core functionality is not that of a SIEM, SOAR software are generally not to be considered to meet the technical description of ‘security information and event management (SIEM) systems’.",
          "quote_sha256": "257bfdd13e50e11d94b8fdfc20e1e594d35c0ff1e2924790c34e0668363cc3fa",
          "char_start": 687,
          "char_end": 881,
          "source_pinpoint": "Recital 5",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-I-point-7",
          "canonical_ref": "celex:32025R2392:annex-I-class-I-point-7",
          "quote_verbatim": "Products with digital elements that collect data from multiple sources, analyse and correlate that data and present it as actionable information for security-related purposes",
          "quote_sha256": "ce546e5610a53740eeef9d0236355102a43c550b375f64d18a5fb408cc9351a5",
          "char_start": 0,
          "char_end": 174,
          "source_pinpoint": "Security information and event management (SIEM) systems",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "6d1e3fc4bf8d3b21ca4c2354054da9d0b02ab1c80dc967add218ac63f5a0715d"
    },
    {
      "edge_id": "recital-5__annex-I-class-I-point-11__provides_guidance_for",
      "source": "recital-5",
      "target": "annex-I-class-I-point-11",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "provides_guidance_for",
      "reasoning": "The smartphone example in Recital 5 shows that integration of an operating-system component does not by itself satisfy the Annex I operating-system category.",
      "source_quote": "as a smartphone’s core functionality is not that of an operating system or of a password manager, it is generally not to be considered to meet the technical description of such product categories.",
      "target_quote": "Software products with digital elements that provide an abstract interface of the underlying hardware and control the execution of software",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-5",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-I-point-11",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-5",
          "canonical_ref": "celex:32025R2392:recital-5",
          "quote_verbatim": "as a smartphone’s core functionality is not that of an operating system or of a password manager, it is generally not to be considered to meet the technical description of such product categories.",
          "quote_sha256": "73264f58d22cf3e25d66c6b7a1a490d60bdfe9975b52c1bfc3e200393ec363e8",
          "char_start": 1127,
          "char_end": 1323,
          "source_pinpoint": "Recital 5",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-I-point-11",
          "canonical_ref": "celex:32025R2392:annex-I-class-I-point-11",
          "quote_verbatim": "Software products with digital elements that provide an abstract interface of the underlying hardware and control the execution of software",
          "quote_sha256": "470578b8f0cc5f070747db679013d910221d5943083c050c666d0d7696a32c66",
          "char_start": 0,
          "char_end": 139,
          "source_pinpoint": "Operating systems",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "363df3b334c209e335cdcb167ccd76e972fcd33c88b609894119acdfae028823"
    },
    {
      "edge_id": "recital-5__annex-I-class-I-point-3__provides_guidance_for",
      "source": "recital-5",
      "target": "annex-I-class-I-point-3",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 5 likewise separates a smartphone from the Annex I password-manager description even where it incorporates password-management components.",
      "source_quote": "as a smartphone’s core functionality is not that of an operating system or of a password manager, it is generally not to be considered to meet the technical description of such product categories.",
      "target_quote": "Products with digital elements that store passwords, locally on a device or on a remote server",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-5",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-I-point-3",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-5",
          "canonical_ref": "celex:32025R2392:recital-5",
          "quote_verbatim": "as a smartphone’s core functionality is not that of an operating system or of a password manager, it is generally not to be considered to meet the technical description of such product categories.",
          "quote_sha256": "73264f58d22cf3e25d66c6b7a1a490d60bdfe9975b52c1bfc3e200393ec363e8",
          "char_start": 1127,
          "char_end": 1323,
          "source_pinpoint": "Recital 5",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-I-point-3",
          "canonical_ref": "celex:32025R2392:annex-I-class-I-point-3",
          "quote_verbatim": "Products with digital elements that store passwords, locally on a device or on a remote server",
          "quote_sha256": "f23f7880102e0c45014839e575db3f9c1f9b07828483c9dcd7d5ea6f4a6d258c",
          "char_start": 0,
          "char_end": 94,
          "source_pinpoint": "Password managers",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "3d490b95e9d48fbe6cb99760a327b65d25b0445998d3e7f36ef2fa33e26b0789"
    },
    {
      "edge_id": "recital-5__article-2-paragraph-1__provides_guidance_for",
      "source": "recital-5",
      "target": "article-2-paragraph-1",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 5’s general core-functionality boundary guides use of the Article 2(1) Annex I descriptions: functional capability alone is insufficient for Annex III category classification.",
      "source_quote": "a product with digital elements that has the ability to perform the functions of a product category set out in Annexes III and IV to Regulation (EU) 2024/2847 but whose core functionality itself is different from that of such product category is not to be considered to meet the technical description of that product category.",
      "target_quote": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-5",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-1",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-5",
          "canonical_ref": "celex:32025R2392:recital-5",
          "quote_verbatim": "a product with digital elements that has the ability to perform the functions of a product category set out in Annexes III and IV to Regulation (EU) 2024/2847 but whose core functionality itself is different from that of such product category is not to be considered to meet the technical description of that product category.",
          "quote_sha256": "bf168d429d5698daa03951ee7207d67f425eb8e1068b142920a70107c4df5c51",
          "char_start": 19,
          "char_end": 345,
          "source_pinpoint": "Recital 5",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-1",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-1",
          "quote_verbatim": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
          "quote_sha256": "292d681be88f6480f2d608c08c601350d284661e5e8ad04e70e8fdf5ee6afb12",
          "char_start": 0,
          "char_end": 200,
          "source_pinpoint": "Article 2 paragraph 1",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "36a7ace8bfe7bc589fc8323afccc23b9b4302f751ac2b8a0f8ef684ea7f243a5"
    },
    {
      "edge_id": "recital-5__article-2-paragraph-2__provides_guidance_for",
      "source": "recital-5",
      "target": "article-2-paragraph-2",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "Because Recital 5 expressly spans Annexes III and IV, its core-functionality boundary also guides Article 2(2): functional capability does not alone establish a critical-product classification under Annex II.",
      "source_quote": "a product with digital elements that has the ability to perform the functions of a product category set out in Annexes III and IV to Regulation (EU) 2024/2847 but whose core functionality itself is different from that of such product category is not to be considered to meet the technical description of that product category.",
      "target_quote": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-5",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-2",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-5",
          "canonical_ref": "celex:32025R2392:recital-5",
          "quote_verbatim": "a product with digital elements that has the ability to perform the functions of a product category set out in Annexes III and IV to Regulation (EU) 2024/2847 but whose core functionality itself is different from that of such product category is not to be considered to meet the technical description of that product category.",
          "quote_sha256": "bf168d429d5698daa03951ee7207d67f425eb8e1068b142920a70107c4df5c51",
          "char_start": 19,
          "char_end": 345,
          "source_pinpoint": "Recital 5",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-2",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-2",
          "quote_verbatim": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
          "quote_sha256": "2ea6bf7a151fbeeb59c0fbc589d43344c97a78aa7bd8c33276719d9d946ad0b9",
          "char_start": 0,
          "char_end": 181,
          "source_pinpoint": "Article 2 paragraph 2",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "f1462870f4a229261936e93112c0bc5c69ef630dec1ed4eca531095208770698"
    },
    {
      "edge_id": "recital-7__article-2-paragraph-1__provides_guidance_for",
      "source": "recital-7",
      "target": "article-2-paragraph-1",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "Recital 7 clarifies that examples embedded in the Annex I technical descriptions are illustrative rather than exhaustive, guiding interpretation of Article 2(1).",
      "source_quote": "Such examples are provided for illustrative purposes only and are not an exhaustive list.",
      "target_quote": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-7",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-1",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-7",
          "canonical_ref": "celex:32025R2392:recital-7",
          "quote_verbatim": "Such examples are provided for illustrative purposes only and are not an exhaustive list.",
          "quote_sha256": "99a1033733a5826d4c5016cc0dcb32a6892fe2b9d7d1a74d16b1571b22348364",
          "char_start": 190,
          "char_end": 279,
          "source_pinpoint": "Recital 7",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-1",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-1",
          "quote_verbatim": "The technical description of the categories of products with digital elements under classes I and II listed in Annex III to Regulation (EU) 2024/2847 shall be as set out in Annex I to this Regulation.",
          "quote_sha256": "292d681be88f6480f2d608c08c601350d284661e5e8ad04e70e8fdf5ee6afb12",
          "char_start": 0,
          "char_end": 200,
          "source_pinpoint": "Article 2 paragraph 1",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "8165f41562d00deae5a4b363b827fae78817ae936a179ee66f72730504354808"
    },
    {
      "edge_id": "recital-7__article-2-paragraph-2__provides_guidance_for",
      "source": "recital-7",
      "target": "article-2-paragraph-2",
      "source_type": "recital",
      "target_type": "article_paragraph",
      "relation": "provides_guidance_for",
      "reasoning": "That illustrative-not-exhaustive instruction applies equally when Article 2(2) relies on Annex II category descriptions.",
      "source_quote": "Such examples are provided for illustrative purposes only and are not an exhaustive list.",
      "target_quote": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
      "confidence": "high",
      "family": "recital_to_provision",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-7",
      "target_canonical_ref": "celex:32025R2392:article-2:paragraph-2",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-7",
          "canonical_ref": "celex:32025R2392:recital-7",
          "quote_verbatim": "Such examples are provided for illustrative purposes only and are not an exhaustive list.",
          "quote_sha256": "99a1033733a5826d4c5016cc0dcb32a6892fe2b9d7d1a74d16b1571b22348364",
          "char_start": 190,
          "char_end": 279,
          "source_pinpoint": "Recital 7",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "article-2-paragraph-2",
          "canonical_ref": "celex:32025R2392:article-2:paragraph-2",
          "quote_verbatim": "The technical description of the categories of products with digital elements listed in Annex IV to Regulation (EU) 2024/2847 shall be as set out in the Annex II to this Regulation.",
          "quote_sha256": "2ea6bf7a151fbeeb59c0fbc589d43344c97a78aa7bd8c33276719d9d946ad0b9",
          "char_start": 0,
          "char_end": 181,
          "source_pinpoint": "Article 2 paragraph 2",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "1f1f7db3bc33546d4d3b5915fd8f6e4a86c513b62a38fe55e1f637a913474b7a"
    },
    {
      "edge_id": "recital-8__annex-I-class-II-point-3__refines",
      "source": "recital-8",
      "target": "annex-I-class-II-point-3",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "refines",
      "reasoning": "Recital 8 identifies AVA_VAN as the standardised expression of resistance levels, refining the Annex I Class II microprocessor requirement for AVA_VAN 2 or 3.",
      "source_quote": "AVA_VAN level is an extensively used and standardised way to express such a level of resistance.",
      "target_quote": "designed to provide protection of AVA_VAN level 2 or 3, as set out in the Common Criteria and the Common Evaluation Methodology.",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-8",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-II-point-3",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-8",
          "canonical_ref": "celex:32025R2392:recital-8",
          "quote_verbatim": "AVA_VAN level is an extensively used and standardised way to express such a level of resistance.",
          "quote_sha256": "2b21f9b693af06914d6e7724511c918442b914e5555d7ff19c2859e62d695c23",
          "char_start": 399,
          "char_end": 495,
          "source_pinpoint": "Recital 8",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-II-point-3",
          "canonical_ref": "celex:32025R2392:annex-I-class-II-point-3",
          "quote_verbatim": "designed to provide protection of AVA_VAN level 2 or 3, as set out in the Common Criteria and the Common Evaluation Methodology.",
          "quote_sha256": "f24b15663177bdeca8453189c0b057ff29c6bbd842fdb83309a22e808ccbc21e",
          "char_start": 229,
          "char_end": 357,
          "source_pinpoint": "Tamper-resistant microprocessors",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "b258fff9f36bdd0cea1d2a65b7e0edd51419e1817b86d0e71d0c7a2090beef50"
    },
    {
      "edge_id": "recital-8__annex-I-class-II-point-4__refines",
      "source": "recital-8",
      "target": "annex-I-class-II-point-4",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "refines",
      "reasoning": "The recital’s account of standardised AVA_VAN resistance levels makes the Class II microcontroller threshold in Annex I more precise.",
      "source_quote": "AVA_VAN level is an extensively used and standardised way to express such a level of resistance.",
      "target_quote": "designed to provide protection of AVA_VAN level 2 or 3, as set out in the Common Criteria and the Common Evaluation Methodology.",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-8",
      "target_canonical_ref": "celex:32025R2392:annex-I-class-II-point-4",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-8",
          "canonical_ref": "celex:32025R2392:recital-8",
          "quote_verbatim": "AVA_VAN level is an extensively used and standardised way to express such a level of resistance.",
          "quote_sha256": "2b21f9b693af06914d6e7724511c918442b914e5555d7ff19c2859e62d695c23",
          "char_start": 399,
          "char_end": 495,
          "source_pinpoint": "Recital 8",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-I-class-II-point-4",
          "canonical_ref": "celex:32025R2392:annex-I-class-II-point-4",
          "quote_verbatim": "designed to provide protection of AVA_VAN level 2 or 3, as set out in the Common Criteria and the Common Evaluation Methodology.",
          "quote_sha256": "f24b15663177bdeca8453189c0b057ff29c6bbd842fdb83309a22e808ccbc21e",
          "char_start": 230,
          "char_end": 358,
          "source_pinpoint": "Tamper-resistant microcontrollers",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "840d528f31b102ddd64d5863b5e8246371b7ac0d47d8884c0af4cf9d58cbfc8c"
    },
    {
      "edge_id": "recital-8__annex-II-point-3__refines",
      "source": "recital-8",
      "target": "annex-II-point-3",
      "source_type": "recital",
      "target_type": "annex_point",
      "relation": "refines",
      "reasoning": "Recital 8 connects AVA_VAN to the Common Criteria and Common Evaluation Methodology, refining the Annex II secure-element threshold of at least AVA VAN.4.",
      "source_quote": "AVA_VAN levels are set out in the publicly available Common Criteria and Common Evaluation Methodology standards",
      "target_quote": "Secure elements are designed to provide protection of at least AVA VAN.4, as set out in the Common Criteria or the Common Evaluation Methodology.",
      "confidence": "high",
      "family": "recital_to_annex",
      "scope": "intra_expression",
      "assertion_mode": "explicit_recital",
      "directionality": "directed",
      "legal_effect": "interpretive",
      "status": "accepted",
      "source_canonical_ref": "celex:32025R2392:recital-8",
      "target_canonical_ref": "celex:32025R2392:annex-II-point-3",
      "evidence_anchors": [
        {
          "role": "source",
          "node_id": "recital-8",
          "canonical_ref": "celex:32025R2392:recital-8",
          "quote_verbatim": "AVA_VAN levels are set out in the publicly available Common Criteria and Common Evaluation Methodology standards",
          "quote_sha256": "32e219a669d614afd59e460d614f9078f3672de984d9cfa044782d19998e8160",
          "char_start": 496,
          "char_end": 608,
          "source_pinpoint": "Recital 8",
          "source_attribution_id": "src-official-drive-32025r2392"
        },
        {
          "role": "target",
          "node_id": "annex-II-point-3",
          "canonical_ref": "celex:32025R2392:annex-II-point-3",
          "quote_verbatim": "Secure elements are designed to provide protection of at least AVA VAN.4, as set out in the Common Criteria or the Common Evaluation Methodology.",
          "quote_sha256": "91cebb30203f9b35a6d2a0ca39ab99b0cec00b8a09bdda2f03355c6b54d1fc84",
          "char_start": 284,
          "char_end": 429,
          "source_pinpoint": "Smartcards or similar devices, including secure elements",
          "source_attribution_id": "src-official-drive-32025r2392"
        }
      ],
      "evidence_attribution_ids": [],
      "content_sha256": "4db67a9e00e7e510cd2365a74aabe7df382918829f74cac7c47850a8a79ac215"
    }
  ],
  "intentional_absences": [
    {
      "source": "recital-9",
      "reason": "Committee-opinion recital contains no defensible internal relation to a provision or annex point."
    }
  ],
  "qa_lineage": {
    "mapping_pre_qa_sha256": "54e7aea5c8306e5f960f1f5e8d6c266d6be7fabcc0da3545dbbc20cd3a900413",
    "qa_round_1_sha256": "bb317e67ce29fa39ad09b7510abdcbbb54e48687dea72800868361e8fe546d26",
    "qa_round_2_sha256": "adadee39749afab4ba08993eb1900d520422d57fe8e8355ce2fbd18439cf9425"
  },
  "preamble": [
    {
      "id": "preamble-legal-basis",
      "type": "preamble_legal_basis",
      "canonical_ref": "celex:32025R2392:preamble:legal-basis",
      "text": "Having regard to Regulation (EU) 2024/2847 of the European Parliament and of the Council of 23 October 2024 on horizontal cybersecurity requirements for products with digital elements and amending Regulations (EU) No 168/2013 and (EU) 2019/1020 and Directive (EU) 2020/1828 (Cyber Resilience Act) (1), and in particular Article 7(4) thereof,",
      "text_sha256": "9ef18de8fcebfe989b54930ab4f5b9d4984a04cf89937ba71df4b54d1b4b3ee0",
      "official_source_url": "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32025R2392",
      "official_source_locator": "Preamble legal-basis paragraph immediately before 'Whereas:'",
      "outbound_relations": [],
      "inbound_relations": []
    }
  ]
}
```
