"""Editorial sample reports for crypto-focus workflows. Not live paid runs."""
from __future__ import annotations

from typing import Any

from app.services.eur_pricing import PRICES, eur_to_acp
from app.services.workflow_execution import find_workflow_template

SAMPLE_SLUGS = (
    "token-risk-report",
    "token-listing-pack",
    "crypto-campaign-builder",
    "exchange-listing-submission-pack",
    "token-risk-report-pro",
)

DISCLAIMER = (
    "This is a fictional editorial sample, not a report on the buyer's token. "
    "It does not promise yield, an audit opinion, or an exchange listing."
)

QUALITY_CONTRACTS: dict[str, list[str]] = {
    "token-risk-report": [
        "Risk snapshot",
        "Trust signals",
        "Operational flags",
        "Evidence gaps",
    ],
    "token-listing-pack": [
        "Token bio",
        "Project description",
        "Listing answers",
    ],
    "crypto-campaign-builder": [
        "Campaign plan",
        "Post ideas",
        "Contest mechanics",
    ],
    "exchange-listing-submission-pack": [
        "Exchange form answers",
        "Due-diligence packet",
        "Reviewer memo",
        "Claims to avoid",
    ],
    "token-risk-report-pro": [
        "Risk scorecard",
        "Evidence request list",
        "Liquidity and holder flags",
        "Buyer-ready summary",
    ],
}

_SAMPLES: dict[str, dict[str, Any]] = {
    "token-risk-report": {
        "score": "Not assessed — evidence required",
        "summary": "Fictional evidence checklist for SampleChain SMPL. Liquidity and holder concentration are unverified.",
        "sections": [
            {
                "title": "Risk snapshot",
                "body": (
                    "SampleChain SMPL is a fictional utility token used only in this sample. "
                    "The checklist identifies missing evidence, not investment merit. "
                    "Public materials name a treasury wallet, but they do not publish a signed reserve attestation. "
                    "Until that evidence exists, operational risk cannot be assessed."
                ),
            },
            {
                "title": "Trust signals",
                "body": (
                    "The sample project publishes a docs site, a contract address, and a team contact form. "
                    "Those items are necessary, not sufficient. No independent code review is attached. "
                    "Social accounts exist, but posting cadence is irregular."
                ),
            },
            {
                "title": "Operational flags",
                "body": (
                    "Top-holder concentration cannot be confirmed from the sample pack. "
                    "The sample does not provide verified pool depth or a slippage calculation. "
                    "Upgrade authority is described as a multisig, but signer identities are missing."
                ),
            },
            {
                "title": "Evidence gaps",
                "body": (
                    "Request: signed treasury statement, current holder distribution, pool lock proof, "
                    "and the upgrade policy. This sample does not certify the token and does not recommend buying or selling it."
                ),
            },
        ],
    },
    "token-listing-pack": {
        "score": "Listing copy ready for editor review",
        "summary": "Fictional listing answers for SampleChain SMPL. Copy is reusable; it is not a submission to any venue.",
        "sections": [
            {
                "title": "Token bio",
                "body": (
                    "SMPL is a fictional work-tracking token for SampleChain contributors. "
                    "Holders can vote on documentation bounties. The token is not described as equity, yield, or a claim on revenue."
                ),
            },
            {
                "title": "Project description",
                "body": (
                    "SampleChain publishes public docs, a testnet faucet, and a contributor guide. "
                    "The product is a coordination tool. No mainnet usage numbers are claimed in this sample."
                ),
            },
            {
                "title": "Listing answers",
                "body": (
                    "Token name: SampleChain. Ticker: SMPL. Contract: fictional sample address, not a live deployment. "
                    "Use of funds: documentation, testnet operations, community moderation. "
                    "Restricted claims: no listing guarantee, no price target, no partnership that is not in the evidence pack."
                ),
            },
        ],
    },
    "crypto-campaign-builder": {
        "score": "Campaign draft ready",
        "summary": "Fictional 14-day plan for SampleChain SMPL. Channels and posts are examples, not paid placements.",
        "sections": [
            {
                "title": "Campaign plan",
                "body": (
                    "Days 1-3: publish the docs changelog and a risk-gap note. "
                    "Days 4-9: contributor AMAs in Telegram and X, with questions collected in advance. "
                    "Days 10-14: recap what shipped and what evidence is still missing. "
                    "No incentive is paid for undisclosed promotion."
                ),
            },
            {
                "title": "Post ideas",
                "body": (
                    "Post 1: what SMPL is and is not. Post 2: how to read the public contract page. "
                    "Post 3: open evidence gaps. Post 4: contributor office hours. "
                    "Each post links to the same public docs, not to a price chart."
                ),
            },
            {
                "title": "Contest mechanics",
                "body": (
                    "Optional quiz on the contributor guide. Reward is a documentation badge, not tokens. "
                    "Duplicate accounts are disqualified. The contest does not require buying SMPL."
                ),
            },
        ],
    },
    "exchange-listing-submission-pack": {
        "score": "Reviewer pack incomplete until evidence arrives",
        "summary": "Fictional exchange-facing pack for SampleChain SMPL. It prepares answers; it does not submit or secure a listing.",
        "sections": [
            {
                "title": "Exchange form answers",
                "body": (
                    "Legal entity: SampleChain Foundation (fictional). Token utility: contributor coordination. "
                    "Circulating supply source: public genesis table. Markets: none claimed. "
                    "Contact: listings@samplechain.example."
                ),
            },
            {
                "title": "Due-diligence packet",
                "body": (
                    "Attach: whitepaper excerpt, contract source, treasury policy, and incident history. "
                    "This sample lists the packet. It does not invent audits, licenses, or volume."
                ),
            },
            {
                "title": "Reviewer memo",
                "body": (
                    "Reviewer should treat missing reserve proof and unnamed multisig signers as blockers. "
                    "Narrative quality is secondary to evidence. A complete memo can still end in 'not ready'."
                ),
            },
            {
                "title": "Claims to avoid",
                "body": (
                    "Do not write that a listing is likely, that liquidity is guaranteed, or that SMPL is an investment. "
                    "Do not name exchanges that have not confirmed a process."
                ),
            },
        ],
    },
    "token-risk-report-pro": {
        "score": "Not assessed — evidence required",
        "summary": "Fictional due-diligence checklist for SampleChain SMPL. Liquidity, holders, and treasury controls still need evidence.",
        "sections": [
            {
                "title": "Risk scorecard",
                "body": (
                    "Disclosure, liquidity, holder transparency and operational controls all need independent verification. "
                    "No numeric risk rating is assigned; a missing document is not a finding of risk severity."
                ),
            },
            {
                "title": "Evidence request list",
                "body": (
                    "1. Signed treasury balances. 2. Current top-20 holders. 3. Pool lock or unlock schedule. "
                    "4. Upgrade and pause policy. 5. Incident log for the last 12 months."
                ),
            },
            {
                "title": "Liquidity and holder flags",
                "body": (
                    "Sample pool depth is described as modest. A single wallet is rumored to hold a large share; "
                    "the rumor is unverified and stays a flag, not a finding. No wash-trading conclusion is drawn."
                ),
            },
            {
                "title": "Buyer-ready summary",
                "body": (
                    "SampleChain SMPL can be described as an unfinished disclosure case. "
                    "A buyer of this workflow would receive the same section structure for their own inputs. "
                    "This page is not that buyer report and is not investment, audit, or listing advice."
                ),
            },
        ],
    },
}


def _price_block(slug: str) -> dict[str, str]:
    eur = str(PRICES[slug])
    acp = str(eur_to_acp(eur))
    racp = str(eur_to_acp(eur) * 10)
    return {
        "price_eur": eur,
        "settlement_acp": acp,
        "racp_equivalent": racp,
        "racp_note": "Display equivalent, not an ERC-20 balance or market price. 1 EUR = 100 ACP. 1 ACP = 10 rACP equivalents.",
    }


def sample_report(slug: str) -> dict[str, Any] | None:
    template = find_workflow_template(slug)
    sample = _SAMPLES.get(slug)
    if template is None or sample is None:
        return None
    prices = _price_block(slug)
    return {
        "workflow_slug": slug,
        "title": template.title,
        "sample": True,
        "disclaimer": DISCLAIMER,
        "score": sample["score"],
        "summary": sample["summary"],
        "sections": sample["sections"],
        "quality_contract": QUALITY_CONTRACTS.get(slug, []),
        "quality_note": "Required section titles are a string contract. Matching text does not prove report quality or truth.",
        "sample_report_url": f"/sample-reports/{slug}",
        **prices,
    }


def list_quality_contracts() -> dict[str, list[str]]:
    return {slug: list(items) for slug, items in QUALITY_CONTRACTS.items()}
