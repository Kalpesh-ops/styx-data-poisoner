import cv2
import numpy as np
from PIL import Image
import torch
import torchvision.transforms as T
from datetime import datetime

WATERMARK_PREFIX = "styx"
TERMINATOR = "##" # A special string to signify the end of the message

def tensor_to_cv2(tensor_image):
    """Converts a PyTorch tensor to an OpenCV image."""
    # Squeeze the batch dimension if it exists
    if tensor_image.dim() == 4 and tensor_image.shape[0] == 1:
        tensor_image = tensor_image.squeeze(0)
    # Convert tensor to numpy array
    numpy_image = tensor_image.cpu().mul(255).byte().numpy()
    # Change from CHW (PyTorch) to HWC (OpenCV)
    numpy_image = np.transpose(numpy_image, (1, 2, 0))
    # Convert from RGB to BGR for OpenCV
    return cv2.cvtColor(numpy_image, cv2.COLOR_RGB2BGR)

def cv2_to_tensor(cv2_image):
    """Converts an OpenCV image back to a PyTorch tensor."""
    # Convert from BGR to RGB
    rgb_image = cv2.cvtColor(cv2_image, cv2.COLOR_BGR2RGB)
    # Convert to a PIL Image first, then to a tensor
    pil_image = Image.fromarray(rgb_image)
    return T.ToTensor()(pil_image)

def to_binary(data):
    """Convert string data to a binary string."""
    return ''.join(format(ord(i), '08b') for i in data)

def to_string(binary_data):
    """Convert a binary string back to string data."""
    l = [binary_data[i:i+8] for i in range(0, len(binary_data), 8)]
    decoded_chars = []
    for byte in l:
        if len(byte) == 8:
            decoded_chars.append(chr(int(byte, 2)))
    return "".join(decoded_chars)

def embed_watermark(image_tensor, strength=10):
    """
    Embeds a standard 'styx' watermark with a timestamp into an image tensor.
    """
    timestamp = int(datetime.now().timestamp())
    watermark_data = f"{WATERMARK_PREFIX}_{timestamp}{TERMINATOR}"
    watermark_binary = to_binary(watermark_data)
    
    img = tensor_to_cv2(image_tensor)
    height, width, _ = img.shape
    
    watermark_idx = 0
    
    for i in range(height):
        for j in range(width):
            if watermark_idx < len(watermark_binary):
                # Modify the least significant bit of the blue channel pixel
                pixel = list(img[i, j])
                pixel[0] = (pixel[0] & ~1) | int(watermark_binary[watermark_idx])
                img[i, j] = tuple(pixel)
                watermark_idx += 1
            else:
                break
        if watermark_idx >= len(watermark_binary):
            break
            
    return cv2_to_tensor(img)

def extract_watermark(image_path):
    """
    Extracts a hidden watermark from an image file.
    """
    try:
        img = cv2.imread(image_path)
        if img is None:
            return {"found": False, "error": "Could not read image file."}
            
        height, width, _ = img.shape
        binary_data = ""
        
        for i in range(height):
            for j in range(width):
                pixel = img[i, j]
                binary_data += str(pixel[0] & 1) # Extract LSB of blue channel
                
                # Check every 8 bits if we found the terminator
                if len(binary_data) % 8 == 0:
                    decoded_str = to_string(binary_data)
                    if decoded_str.endswith(TERMINATOR):
                        # Found the end of the message
                        clean_data = decoded_str[:-len(TERMINATOR)]
                        parts = clean_data.split('_')
                        if len(parts) == 2 and parts[0] == WATERMARK_PREFIX:
                            timestamp = int(parts[1])
                            poison_date = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
                            return {
                                "found": True,
                                "message": f"Styx watermark detected.",
                                "poisoned_on": poison_date,
                            }
                        else:
                            # Found terminator but data is corrupt
                            return {"found": False, "message": "Incomplete or corrupt watermark found."}
        
        return {"found": False, "message": "No valid Styx watermark detected."}

    except Exception as e:
        return {"found": False, "error": f"An error occurred during extraction: {str(e)}"}
