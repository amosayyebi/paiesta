# Paiesta — Persian AI of ESTA

**Paiesta** is a local-first, modular AI-agent framework initiated by **ESTA**, an Iranian knowledge-based company working across clean and renewable energy, engineering, design, and construction.

Paiesta is being developed to bring practical AI agents into engineering organizations and EPC environments: working with technical documents, supporting project workflows, connecting to approved tools and systems, and gradually extending into broader enterprise operations.

> **Project commitment:** Paiesta and its domain-specific spins are intended to remain free and open source permanently. Revenue may come from installation, commissioning, support, integration, and customer-specific customization—not from charging for the framework itself.

🌐 **Website:** [paiesta.com](https://paiesta.com)  
🏢 **ESTA:** [etsaco.ir](https://etsaco.ir)  
💻 **Repository:** [github.com/amosayyebi/paiesta](https://github.com/amosayyebi/paiesta)

---

## One framework, multiple domain spins

Paiesta is designed as a shared foundation with specialized versions—known as **spins**—for different industries and work environments. Each spin can add its own domain tools, interfaces, integrations, and workflows while reusing the common foundation.

| Spin / branch | Purpose | Status |
|---|---|---|
| **Paiesta Core** · [`core`](https://github.com/amosayyebi/paiesta/tree/Paiesta-core) | General local AI-agent foundation: agent runtime, Control Center, MCP tools, document workflows, QAD memory, search, and scheduling | Active development line; current source candidate is not yet cleared for public release |
| **Paiesta Green** | Intelligent management of industrial greenhouses, including sensor monitoring and smart control of actuators and greenhouse control systems | Planned |
| **Paiesta EPC** | Engineering and EPC workflows: technical knowledge, project documents, reports, correspondence, and execution follow-up | Product direction |
| **Paiesta Office** | General company operations: correspondence, archives, website operations, and planned finance, accounting, and tax assistance | Product direction |

The names above describe the intended product family. A branch or spin should be treated as available only when its own source, documentation, release notes, and licensing are published.

## What Paiesta is being built to do

- Run AI-agent workflows with a local-first approach and replaceable language models.
- Work with engineering and administrative documents.
- Connect models to explicit tools and controlled workflows.
- Support project-oriented and EPC work.
- Provide a foundation for industrial integrations, including sensors and actuators in future domain spins.
- Expand into enterprise administration, correspondence, website management, document archiving, and finance-related assistance as modules mature.

Capabilities vary by spin and release. Do not assume that a roadmap item is already implemented or production-ready.

## Architecture direction

```text
                    Paiesta ecosystem
                           |
                 Shared Paiesta Core
                           |
       +-------------------+-------------------+
       |                   |                   |
   Agent runtime       Memory & tools      Control layer
       |                   |                   |
       +-------------------+-------------------+
                           |
             Domain-specific Paiesta spins
                           |
       +-----------+-----------+-----------+-----------+
       |           |           |           |           |
      Core       Green        EPC        Office     Future spins
```

The model is replaceable: Paiesta's product behavior should not depend on one specific model vendor or model family.

## Open source and sustainability

The long-term commitment is that the framework and its spins remain free to use and open source. Commercial services may include:

- Installation and commissioning
- Configuration and integration
- Technical support and maintenance
- Customer-specific development and customization

The software itself is not intended to become a paid edition or subscription product.

**Licensing and release note:** The currently supplied `core` source identifies RC2.7.1 as a private candidate and lists unresolved public-release gates, including the final license decision for original Paiesta code and third-party compliance work. The project commitment stated above is the intended policy; it does not replace an approved license file. Do not redistribute a source candidate as a cleared public release until its release and licensing gates are resolved.

## Development and contribution

Paiesta is an evolving project. Before using or contributing to a particular spin:

1. Read that branch's README and release notes.
2. Check its publication and security status.
3. Review its license and third-party notices.
4. Use only versions explicitly marked for public release.

For questions about installation, support, integration, or customization, contact the project through the [ESTA website](https://etsaco.ir).

---

**Paiesta — Persian AI of ESTA**  
*Local intelligence for engineering, energy, and industry.*
