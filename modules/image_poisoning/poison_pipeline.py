import torch
import clip
from PIL import Image
import random
import os
import torch.optim as optim
import torchvision.transforms as T
from torchvision.utils import save_image
import json
from datetime import datetime

# --- NEW: Import the watermarking function ---
from .watermarker import embed_watermark

# --- 1. Pre-defined Constants and Preprocessing ---
CLIP_MEAN = [0.48145466, 0.4578275, 0.40821073]
CLIP_STD = [0.26862954, 0.26130258, 0.27577711]

PREPROCESS = T.Compose([
    T.Resize(224, interpolation=T.InterpolationMode.BICUBIC),
    T.CenterCrop(224),
    T.ToTensor(),
    T.Normalize(CLIP_MEAN, CLIP_STD)
])

def _denormalize(tensor):
    """Reverses the CLIP normalization on a tensor."""
    denorm_tensor = tensor.clone()
    for t, m, s in zip(denorm_tensor, CLIP_MEAN, CLIP_STD):
        t.mul_(s).add_(m)
    return torch.clamp(denorm_tensor, 0, 1)


TARGET_CONCEPTS = [
    "a car", "a tree", "a building", "a cat", "a dog",
    "a bird", "a flower", "a mountain", "a river", "a cloud"
]

def _poison_image_step(image_tensor, target_features, model, steps=20, lr=0.1):
    """A generator function that performs the poisoning optimization loop."""
    perturbation = torch.zeros_like(image_tensor, requires_grad=True)
    optimizer = optim.Adam([perturbation], lr=lr)
    cosine_similarity = torch.nn.CosineSimilarity(dim=1)

    for i in range(steps):
        # Progress for this sub-step (from 30% to 90%)
        progress = 30 + int(((i + 1) / steps) * 60)
        yield json.dumps({"status": f"Optimizing perturbation: Step {i+1}/{steps}", "progress": progress})

        optimizer.zero_grad()
        poisoned_tensor = image_tensor + perturbation
        poisoned_features = model.encode_image(poisoned_tensor)
        
        poisoned_features = poisoned_features / poisoned_features.norm(dim=-1, keepdim=True)

        loss = -cosine_similarity(poisoned_features, target_features)
        loss.backward()
        optimizer.step()

        with torch.no_grad():
            perturbation.data.clamp_(-0.05, 0.05)

    final_poisoned_tensor = image_tensor.detach() + perturbation.detach()
    yield _denormalize(final_poisoned_tensor.squeeze(0))


def run_poison_pipeline(input_image_path: str, output_dir: str):
    """
    The main pipeline generator. Loads models, selects a target, poisons the
    image, watermarks it, and saves the result, yielding progress updates.
    """
    try:
        yield json.dumps({"status": "Initializing pipeline...", "progress": 5})
        device = "cuda" if torch.cuda.is_available() else "cpu"

        yield json.dumps({"status": "Loading AI models...", "progress": 10})
        model, _ = clip.load("ViT-B/32", device=device)
        model.eval()

        yield json.dumps({"status": "Analyzing image content...", "progress": 20})
        image = PREPROCESS(Image.open(input_image_path).convert("RGB")).unsqueeze(0).to(device)
        text_tokens = clip.tokenize(TARGET_CONCEPTS).to(device)

        with torch.no_grad():
            logits_per_image, _ = model(image, text_tokens)
            probs = logits_per_image.softmax(dim=-1).cpu().numpy()

        source_concept = TARGET_CONCEPTS[probs.argmax()]
        yield json.dumps({"status": f"Detected image concept: '{source_concept}'", "progress": 25})

        available_targets = [c for c in TARGET_CONCEPTS if c != source_concept]
        target_concept = random.choice(available_targets)
        yield json.dumps({"status": f"Selected poison target: '{target_concept}'", "progress": 30})

        with torch.no_grad():
            target_text_tokens = clip.tokenize([target_concept]).to(device)
            target_features = model.encode_text(target_text_tokens)
            target_features = target_features / target_features.norm(dim=-1, keepdim=True)

        poison_generator = _poison_image_step(image, target_features, model)
        poisoned_tensor = None
        for update in poison_generator:
            if isinstance(update, str):
                yield update
            else:
                poisoned_tensor = update
        
        # --- NEW: Watermarking Step ---
        yield json.dumps({"status": "Embedding invisible watermark...", "progress": 95})
        watermarked_tensor = embed_watermark(poisoned_tensor)

        # --- Stage 4: Save and Return ---
        yield json.dumps({"status": "Saving final image...", "progress": 98})
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        base_name = os.path.basename(input_image_path)
        file_name, _ = os.path.splitext(base_name)
        timestamp = int(datetime.now().timestamp())
        output_filename = f"{timestamp}_{file_name}_poisoned.png"
        output_path = os.path.join(output_dir, output_filename)

        save_image(watermarked_tensor, output_path)
        
        return output_path

    except Exception as e:
        import traceback
        traceback.print_exc()
        yield json.dumps({"status": f"An error occurred: {e}", "progress": 100, "error": True})
        return None

