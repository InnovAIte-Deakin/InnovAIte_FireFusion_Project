# Proposal: Open Sourcing FireFusion

## Context

The project's source code is already publicly available on GitHub. However, there is currently no explicit open source licence at the repository level.

A public repository is not necessarily an open source project. Without a licence, there is no general permission for others to use, modify or redistribute the code beyond the rights provided by law and GitHub's terms.

Considering the academic nature of FireFusion and the fact that the repository is already public, I believe it makes sense to formally open source the project. This would also allow us to apply for the Atlassian Open Source licence, which is the main motivation behind this proposal.

## Advantages of Open Sourcing

### Access to professional project management tools

Atlassian offers free Standard subscriptions for eligible open source projects, including Jira and Confluence. Jira is a professional, industry-standard tool designed for software development teams, whereas Microsoft Planner is a relatively basic task management tool and is not well suited to a project of our size and complexity.

Moving to Jira would allow us to improve several aspects of our development process:

- Sprint planning, backlog management, story points and task estimation.
- Custom workflows, issue dependencies, epics, stories and subtasks.
- Sprint reports, burndown charts and team progress tracking.
- GitHub integration, linking tasks to branches, commits, pull requests and deployments.
- Better visibility and traceability of individual contributions, which is particularly useful in an academic environment.

Confluence could also be used to centralise technical documentation, architectural decisions and knowledge transfer between trimesters.

To qualify, the project must have an OSI-approved licence, downloadable source code, a public project website and publicly accessible Atlassian tools. We would need to confirm whether our GitHub repository satisfies the website requirement and keep private student and assessment information out of public workspaces. Approval is subject to Atlassian's review.

### Other development tools

Many software companies support open source projects by offering free access to professional development tools. Examples include SonarQube Cloud for code quality analysis and JetBrains IDEs for eligible open source development. This would give us more options to improve our development process without introducing additional licence costs, subject to each programme's requirements.

### Contribution to the open source community

FireFusion addresses a real-world problem with potential benefits for the wider community. Open sourcing the project would allow researchers, developers and other students to study our approach, reproduce results where possible, report issues and contribute improvements.

It would also give students practical experience working on an open source project and improve the visibility of their contributions to potential employers. As the project's development continues across multiple trimesters, a clear licence would support long-term collaboration and maintenance.

## Options Considered

### Option 1: MIT

MIT is a popular and permissive open source licence. It allows anyone to use, modify, redistribute and commercially exploit the software, provided that the required copyright and licence notices are retained.

Although simple and widely adopted, MIT would allow third parties to incorporate our code into proprietary products without making their modifications available to the community. Considering the academic nature of the project, I believe this licence is too permissive for our use case.

### Option 2: GNU AGPL v3

The GNU Affero General Public License v3.0 (AGPL-3.0) is an OSI-approved copyleft licence. It allows anyone to use, modify and redistribute the software, including for commercial purposes, but requires forks to remain under the same licence when distributed. It also requires operators of modified versions to offer the corresponding source code to users interacting with them over a network.

This is particularly relevant to FireFusion, as its functionality could be offered as an online service. While AGPL does not prohibit commercial use, it discourages third parties from taking our work, making proprietary modifications and selling access to those modifications without sharing the corresponding source code.

### Option 3: Do Nothing

We could keep the repository public without introducing a licence. This would require no changes, but the project would remain without a clear open source licensing framework and would not satisfy Atlassian's open source licensing requirement.

## Comparison Table

| Criteria | MIT | AGPL v3 | Do Nothing |
| --- | --- | --- | --- |
| OSI-approved open source licence | Yes | Yes | No |
| Publicly accessible source code | Yes | Yes | Yes |
| Permission to modify and redistribute | Yes | Yes | No general permission |
| Commercial use permitted | Yes | Yes | No general permission |
| Proprietary redistribution of covered derivatives allowed | Yes | No | No general permission |
| Source disclosure for modified versions offered over a network | No | Yes | N/A |
| Copyright notices must be retained when redistributing | Yes | Yes | N/A |
| Meets Atlassian's open source licence requirement | Yes | Yes | No |
| Allows us to formally contribute to the open source community | Yes | Yes | No |

## Recomendation

I propose adopting the GNU AGPL v3 licence for FireFusion. MIT is too permissive for the objectives of this project, particularly regarding the potential commercial exploitation of student contributions through closed-source products or services. AGPL provides a better balance between allowing the community to benefit from our work and ensuring that covered derivative versions remain open under the conditions of the licence.

Given that InnovAIte is an internal academic company at Deakin University and that FireFusion's repository is already public, formally open sourcing the project seems like a natural next step.

Before merging this PR, we should confirm approval from the leadership and check the compatibility of existing dependencies, datasets and model assets. Once merged, we can apply for the Atlassian Open Source programme. The adoption of Jira and Confluence can then be discussed with the team.

## References

- [Deakin University – Intellectual Property](https://www.deakin.edu.au/students/research-support/policies-and-procedures/intellectual-property)
- [Atlassian – Open Source Project Licence Request](https://www.atlassian.com/software/views/open-source-license-request)
- [Atlassian – Purchasing and Licensing FAQ](https://www.atlassian.com/licensing/purchase-licensing)
- [Atlassian – Jira and GitHub Integration](https://support.atlassian.com/jira-cloud-administration/docs/integrate-jira-software-with-github/)
- [GitHub – Licensing a Repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)
- [Open Source Initiative – Frequently Asked Questions](https://opensource.org/faq)
- [Open Source Initiative – MIT Licence](https://opensource.org/license/mit)
- [Open Source Initiative – GNU AGPL v3](https://opensource.org/license/agpl-3-0)
- [SonarSource – Open Source Editions](https://www.sonarsource.com/open-source-editions/)
- [JetBrains – Licences for Open Source Development](https://www.jetbrains.com/community/opensource/)
