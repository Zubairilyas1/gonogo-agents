# S24 model comparison

Comparison run complete: **True**

The user selected a local teacher instead of the work plan's hosted comparator. No paid API calls were made.

| Model | Scored/attempted | MAE | Within 1 | Usable rate | Valid JSON | Real IDs | Mean ms | API $/score |
|---|---|---|---|---|---|---|---|---|
| base | 43/60 | 1.7674 | 0.6047 | 0.7167 | 1.0000 | 0.7371 | 9676.2089 | 0 |
| finetuned | 59/60 | 1.2712 | 0.6102 | 0.9833 | 1.0000 | 0.9950 | 12276.5102 | 0 |
| teacher | 59/60 | 2.2203 | 0.3051 | 0.9833 | 1.0000 | 0.9952 | 1590.6661 | 0 |

MAE and within-one share use only numeric, schema-valid predictions with valid supplied citations. Usable rate uses all attempts; errors and abstentions are not silently dropped. JSON validity is syntactic, and valid IDs do not prove factual support. Each example has one attempt, without repair/retry. Latency includes cold-start effects; API cost excludes local hardware/electricity.

Human references by dimension: {"demand_pain": 16, "competition": 12, "differentiation": 14, "feasibility": 0, "risk": 18, "learning": 0}

## Observed case where fine-tuning did not help

```json
{
  "id": "card_62bbd321651c:differentiation",
  "dimension": "differentiation",
  "human_score": 3,
  "reference_reason": "Adaptional reviews claims for property and casualty insurers. Avallon handles routine claims calls and documents, while Aegis helps healthcare providers appeal denials. These workflows differ, but the evidence leaves open whether Avallon also offers claims review.",
  "evidence": [
    {
      "evidence_id": "card_62bbd321651c#c0",
      "source": "yc",
      "quote": "Adaptional - AI-powered insurance claims review Adaptional is building agentic AI for insurance claims. Claims are 75% of every dollar in the $1T insurance industry -- and one of the most under-optimized areas, still managed by adjusters working hundreds of files by hand. We're changing this with AI claims review agents, already deployed at some of the major P&C carriers."
    },
    {
      "evidence_id": "card_2b2276ed92b8#c0",
      "source": "yc",
      "quote": "cubic - AI-powered code review platform Code review is a major bottleneck for software teams, and the rise of AI-generated code is making the problem worse. Reviewing large volumes of code slows devs down, and increases the chances of bugs slipping through. That's why we're building cubic: an intelligent code review platform that helps devs merge PRs 28% faster. How?"
    },
    {
      "evidence_id": "card_5a168bc3d7d9#c0",
      "source": "yc",
      "quote": "Avallon AI - AI agents for insurance claims operations Avallon automates insurance claims operations with AI agents that handle routine calls and documents processing."
    },
    {
      "evidence_id": "card_c29d440a4030#c0",
      "source": "yc",
      "quote": "Aegis - AI Agents to win denied health insurance claims. Aegis is the all-in-one platform that helps healthcare providers recover lost revenue by automating insurance denial appeals\u2014from intake to resolution. Built for billing teams, healthcare providers and hospitals."
    }
  ],
  "base": {
    "score": 3.0,
    "confidence": 0.9,
    "evidence_ids": [
      "card_62bbd321651c#c0",
      "card_2b2276ed92b8#c0",
      "card_5a168bc3d7d9#c0",
      "card_c29d440a4030#c0"
    ],
    "reason": "The evidence shows that Adaptional is building an AI-powered insurance claims review platform, which is a clear, evidenced gap in the closest products. The idea addresses the problem of under-optimized insurance claims management by using AI to review claims, which is a meaningful difference supported by evidence."
  },
  "finetuned": {
    "score": 2.0,
    "confidence": 0.8,
    "evidence_ids": [
      "card_62bbd321651c#c0",
      "card_2b2276ed92b8#c0",
      "card_5a168bc3d7d9#c0",
      "card_c29d440a4030#c0"
    ],
    "reason": "Adaptional is building AI-powered insurance claims review agents, which is a meaningful difference from existing products like cubic (code review platform) and Avallon AI (insurance claims operations). The idea addresses a specific user group (insurance claims reviewers) and workflow (automating routine tasks)."
  },
  "base_error": 0.0,
  "finetuned_error": 1.0,
  "explanation": "The fine-tuned score was no closer to the human reference. This observation does not establish the causal reason for the training result."
}
```

Detailed errors, schema validity, abstentions, per-dimension metrics, configured artifact identities and test/training hashes are in comparison.json and the outcomes journal.
