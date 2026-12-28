# Conforme Fiscal

Conformance testing for Brazilian tax software (CBS and IBS), using versioned,
recorded answers from the tax authority's official calculator as a reference.

**Status: feasibility prototype.** What exists today is two Python scripts and a
recorded corpus of 62 cases: the original 22 and a batch of 40. The runner, case
generator, diagnosis and report are planned, not built.

## What the prototype does

- sends the cases to the official calculator, in repeated runs across two separate processes;
- checks that every answer is identical (in the batch, apart from the timestamp and the
  order of the errors);
- rechecks the arithmetic independently (the amounts of each item, their IBS sum and the CBS
  total);
- records inputs, outputs, versions and hashes.

## Check the recorded corpus (no Java, no network)

Standard library only:

    python prova/prova.py --verificar

It checks the original corpus and the batch, and should end with
`total: casos 62; verificacoes 222; ok`.

Tried on Linux with Python 3.12, 3.13 and 3.14.

## Record the corpus again (needs Java 25 and the calculator)

1. Clone the calculator into `oraculo-src` and check out the commit in `manifesto.json`.
2. Generate its database and build its JAR, following its README.
3. Run `python prova/prova.py` for the original corpus.
4. Run `python prova/gravar_lote.py` for the batch.

These commands overwrite the recorded files.

Optional variables: `CALC_SRC` (calculator folder) and `CALC_JAVA` (Java executable).
At startup the calculator queries a tax authority server to compare versions.

## Files

- `prova/prova.py`: the prototype
- `prova/resultado/corpus.json`: recorded cases and answers
- `prova/resultado/manifesto.json`: source, versions and SHA-256 hashes
- `prova/gravar_lote.py`: defines and records the batch
- `prova/resultado/lote-2026-12/`: the batch, 40 cases (rounding, time zones, years, cities,
  item numbering, limits, refusals and simultaneous errors)

The batch also has a `questoes.json`: the question behind each case and what each possible
reading would predict. The codes (`QA-01`, `PAR-DATA`) only group cases by question.

The JAR and database hashes identify the local build; another build may differ.

## Origin of the reference

[ReceitaFederal/calculadora-rtc-regime-regular](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular),
release 1.7.2, commit `f1eebd7ce3157423b1a6aaca7dc1d6c3395452c4`, MIT license.
See [THIRD_PARTY.md](THIRD_PARTY.md). Its source code is not included here.

## Limits

This project is not affiliated with or endorsed by Receita Federal or Serpro.
It measures agreement with one calculator version and does not certify legal
compliance. The 2027 cases use rates given as inputs, because that version has
no 2027 reference rates. All cases are synthetic.
