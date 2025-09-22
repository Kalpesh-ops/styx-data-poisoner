# text_poisoner.py

import random

# A map of common English characters to their visually identical Cyrillic homoglyphs.
HOMOGLYPH_MAP = {
    'a': 'а', 'c': 'с', 'e': 'е', 'o': 'о',
    'p': 'р', 'x': 'х', 'y': 'у', 'A': 'А',
    'B': 'В', 'C': 'С', 'E': 'Е', 'H': 'Н',
    'K': 'К', 'M': 'М', 'O': 'О', 'P': 'Р',
    'T': 'Т', 'X': 'Х'
}

class TextPoisoner:
    def poison_text(self, text: str, poison_rate: float = 0.5) -> str:
        """
        Replaces a percentage of characters in a string with their homoglyphs.

        :param text: The input string to poison.
        :param poison_rate: The probability (0.0 to 1.0) of replacing a character.
        :return: The poisoned string.
        """
        poisoned_chars = []
        for char in text:
            # If the character is in our map and a random check passes, replace it.
            if char in HOMOGLYPH_MAP and random.random() < poison_rate:
                poisoned_chars.append(HOMOGLYPH_MAP[char])
            else:
                poisoned_chars.append(char)
        
        return "".join(poisoned_chars)

# --- Execution Block for Testing ---
if __name__ == '__main__':
    poisoner = TextPoisoner()
    original_text = "The quick brown fox jumps over the lazy dog."
    poisoned_text = poisoner.poison_text(original_text, poison_rate=0.8)

    print(f"Original:  {original_text}")
    print(f"Poisoned:  {poisoned_text}")

    # Although they look the same, the underlying character codes are different.
    are_same = original_text == poisoned_text
    print(f"\nStrings are identical: {are_same}")