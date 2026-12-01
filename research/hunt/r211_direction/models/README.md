# R211 saved models (1 Dec 2026)

These are the final fits on the whole design period (3 Jan 2022 - 31 Mar 2026), kept for reference at Boss's request
("save the neuro network in local, for future reference"). **None of them passed the gates (0 of 13 tests, see
`../results/report.md`), so none is used anywhere in the app.**

| file | what it is |
|---|---|
| `M1-LOG-B_final.json` | baseline logistic regression (R209's 53 inputs): `inputs`, `coef`, `intercept`, `prep` |
| `M2-LOG_final.json` | logistic regression on all inputs (the model chosen for the holdout) |
| `M4-DEEP_final_seed21{1,2,3}.pt` | 6-hidden-layer network (512, 512, 256, 256, 128, 64), one file per seed, float16 `state_dict` |
| `M4-DEEP_final_prep.json` | its inputs, clipping and scaling (`prep`), and each seed's training history (`fits`) |
| `M5-SEQ_final_seed21{1,2,3}.pt` | sequence network (3 convolutions, MaxPool 4, GRU 64 over the last 120 minutes, plus a tabular branch), float16 |
| `M5-SEQ_final_prep.json` | its inputs, scaling, the 18 sequence channels and their per-channel mean / sd (`fits`) |

The tree model (M3-GBM) is a scikit-learn pickle, so it is not in git. It is on Drive with every walk-forward fold model:
`gdrive:IraAlgo-data-lake/brain_models/r211/walk_forward/`. Copies of these files are in
`gdrive:IraAlgo-data-lake/brain_models/r211/final/`.

To load a network: build `r211nets.DeepMLP(nin)` or `r211nets.SeqNet(18, nin)` (`nin` = the number of columns after
`Prep.transform`: the inputs plus one missing flag for each `prep.flag` that is true), then
`model.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in torch.load(path).items()})` and
`model.eval()` (the deep network has 93 inputs, 119 columns after `Prep`; `seq_channels` is empty for it). The output is the
chance that the index is higher 30 minutes after the decision minute. The average of the 3 seeds is the model's answer.
