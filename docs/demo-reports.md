# Demo reports

**Demo data from mock evaluators.** [Open the demo reports site](https://docs.livingprooflabs.com/livingproof-evaluator/demo-reports/).

The released [Verification Reports Action](https://github.com/Living-Proof-Labs/verification-reports-action) builds the site from one Unitree G1 stock MuJoCo hallway trial. That run declares only this repository's two mock evaluators, Mock Evaluator A and Mock Evaluator B. They are plainly fake. Each writes card information only, a title, a purpose and a one-line summary, so the cards show the report's default content. They do not grade, observe or check anything.

Pull requests build the site as a check. A release publishes it here with this manual.

Another repository can demonstrate an evaluator with the same mocks by declaring one or both lines, pinned to a release tag or commit of this repository:

```yaml
- Living-Proof-Labs/livingproof-evaluator@<tag-or-commit>/mock/mock-evaluator-a.json
- Living-Proof-Labs/livingproof-evaluator@<tag-or-commit>/mock/mock-evaluator-b.json
```
