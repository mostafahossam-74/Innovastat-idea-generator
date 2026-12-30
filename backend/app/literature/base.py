from dataclasses import asdict, dataclass, field


@dataclass
class Record:
    source: str  # pubmed | clinicaltrials | prospero | web
    external_id: str
    title: str
    abstract: str = ""
    journal: str = ""
    published: str = ""
    publication_types: list[str] = field(default_factory=list)
    url: str = ""

    @property
    def source_id(self) -> str:
        prefix = {"pubmed": "PMID:", "clinicaltrials": "", "prospero": ""}.get(self.source, "")
        return f"{prefix}{self.external_id}"

    def to_prompt_dict(self) -> dict:
        d = asdict(self)
        d["source_id"] = self.source_id
        # Keep prompts bounded: long abstracts are trimmed, not dropped.
        d["abstract"] = d["abstract"][:3000]
        return d
