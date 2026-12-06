"""Fine-tune skeleton: Kintsugi DAM's Whisper-small encoder → NEW head that predicts plain tone categories
(energy low/steady/high, pace slow/even/fast, tension yes/no). It does not predict clinical levels.
Runs only on data collected under DATA_PROTOCOL.md. usage: python finetune.py train.csv dam/ out/"""
import sys
import torch, torch.nn as nn

LABELS = {"energy": ["low", "steady", "high"], "pace": ["slow", "even", "fast"], "tension": ["no", "yes"]}

class ToneHead(nn.Module):
    def __init__(self, dim: int = 768):
        super().__init__()
        self.heads = nn.ModuleDict({k: nn.Sequential(nn.Linear(dim, 256), nn.GELU(), nn.Dropout(0.2), nn.Linear(256, len(v)))
                                    for k, v in LABELS.items()})
    def forward(self, pooled):
        return {k: h(pooled) for k, h in self.heads.items()}

def main(train_csv: str, dam_dir: str, out_dir: str, epochs: int = 5):
    from transformers import WhisperFeatureExtractor, WhisperModel
    enc = WhisperModel.from_pretrained(dam_dir).encoder          # DAM checkpoint as the starting point
    fe = WhisperFeatureExtractor.from_pretrained("openai/whisper-small")
    for p in list(enc.parameters())[:-40]: p.requires_grad = False  # unfreeze only the top layers
    head = ToneHead(enc.config.d_model)
    opt = torch.optim.AdamW([p for p in enc.parameters() if p.requires_grad] + list(head.parameters()), lr=2e-5)
    import csv, librosa
    rows = list(csv.DictReader(open(train_csv)))                 # clip_path, energy, pace, tension, language
    for ep in range(epochs):
        tot = 0.0
        for r in rows:
            wav, _ = librosa.load(r["clip_path"], sr=16000)
            feats = fe(wav, sampling_rate=16000, return_tensors="pt").input_features
            pooled = enc(feats).last_hidden_state.mean(1)
            logits = head(pooled)
            loss = sum(nn.functional.cross_entropy(logits[k], torch.tensor([LABELS[k].index(r[k])])) for k in LABELS)
            opt.zero_grad(); loss.backward(); opt.step(); tot += loss.item()
        print(f"epoch {ep + 1}: loss {tot / max(1, len(rows)):.3f}")
    torch.save({"head": head.state_dict(), "labels": LABELS}, f"{out_dir}/tone_head.pt"); enc.save_pretrained(out_dir)

if __name__ == "__main__":
    main(*sys.argv[1:4])
