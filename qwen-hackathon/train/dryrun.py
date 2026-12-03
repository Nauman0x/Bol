"""Pre-flight only: 10-step LoRA on Qwen3-1.7B with a toy dataset to prove the Blackwell + Unsloth stack works.
Not part of the submission results."""
from unsloth import FastLanguageModel
from trl import SFTTrainer, SFTConfig
from datasets import Dataset
import torch

m, tok = FastLanguageModel.from_pretrained("unsloth/Qwen3-1.7B", max_seq_length=1024, load_in_4bit=True)
m = FastLanguageModel.get_peft_model(m, r=16, lora_alpha=16, target_modules=["q_proj","k_proj","v_proj","o_proj","gate_proj","up_proj","down_proj"])
ds = Dataset.from_list([{"text": "User: salam\nAssistant: Walaikum assalam! Kaise madad kar sakta hoon?"}] * 64)
SFTTrainer(model=m, tokenizer=tok, train_dataset=ds,
           args=SFTConfig(per_device_train_batch_size=2, max_steps=10, logging_steps=1, output_dir="/tmp/dryrun", report_to="none", dataset_text_field="text")).train()
print("DRYRUN OK, peak VRAM GB:", torch.cuda.max_memory_allocated()/1e9)
