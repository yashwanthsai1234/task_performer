"""
LLM utilities using LiteLLM with automatic fallback
Supports Gemini (primary) and GPT-4 (fallback)
"""
import json
import re
from typing import Dict, List, Optional
import os

from litellm import acompletion
from rich.console import Console

from prompts import SYSTEM_PROMPT

console = Console()

class LLMClient:
    """
    LLM client with automatic fallback from Gemini to GPT-4
    """

    def __init__(self):
        """Initialize LLM client"""
        # Get models from environment
        self.primary_model = os.getenv("PRIMARY_MODEL", "gemini/gemini-2.0-flash-exp")
        self.fallback_model = os.getenv("FALLBACK_MODEL", "gpt-4o")

        # Statistics
        self.call_count = 0
        self.total_tokens = 0

        console.print(f"[cyan]LLM Client initialized[/cyan]")
        console.print(f"[dim]Primary: {self.primary_model} → {self.fallback_model} (auto-fallback)[/dim]")

    async def complete(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2000,
        json_mode: bool = False
    ) -> str:
        """
        Call LLM with automatic fallback

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature
            max_tokens: Max tokens to generate
            json_mode: Whether to request JSON output

        Returns:
            Generated text response
        """
        self.call_count += 1

        # Add system prompt if not present
        if not any(m.get("role") == "system" for m in messages):
            messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

        # Prepare kwargs
        kwargs = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        # Add JSON mode if requested (GPT-4 supports it)
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        # Try primary model first
        try:
            console.print(f"[dim]Calling {self.primary_model}...[/dim]")
            response = await acompletion(model=self.primary_model, **kwargs)
            content = response.choices[0].message.content

            # Track tokens
            if hasattr(response, 'usage') and response.usage:
                tokens = response.usage.total_tokens
                self.total_tokens += tokens
                console.print(f"[dim]Tokens: {tokens} | Total: {self.total_tokens}[/dim]")

            return content

        except Exception as e:
            console.print(f"[yellow]Primary model failed: {e}[/yellow]")
            console.print(f"[cyan]Falling back to {self.fallback_model}...[/cyan]")

            # Try fallback model
            try:
                response = await acompletion(model=self.fallback_model, **kwargs)
                content = response.choices[0].message.content

                # Track tokens
                if hasattr(response, 'usage') and response.usage:
                    tokens = response.usage.total_tokens
                    self.total_tokens += tokens
                    console.print(f"[dim]Tokens: {tokens} | Total: {self.total_tokens}[/dim]")

                return content

            except Exception as fallback_error:
                console.print(f"[red]Fallback model also failed: {fallback_error}[/red]")
                raise Exception(f"Both models failed. Primary: {e}, Fallback: {fallback_error}")

    async def complete_json(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> Dict:
        """
        Call LLM and parse JSON response

        Returns parsed JSON dict
        """
        # Add JSON instruction to last message
        if messages and messages[-1]["role"] == "user":
            messages[-1]["content"] += "\n\nIMPORTANT: Output valid JSON only. No markdown, no explanations."

        response_text = await self.complete(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True
        )

        # Clean response (remove markdown code blocks if present)
        cleaned = response_text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        # Parse JSON
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            console.print(f"[red]JSON parse error: {e}[/red]")
            console.print(f"[red]Response was: {cleaned[:500]}[/red]")

            # Try to extract JSON from response
            json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group(0))
                except:
                    pass

            raise ValueError(f"Could not parse JSON from LLM response: {cleaned[:200]}")

    async def complete_with_image(
        self,
        text_prompt: str,
        image_path: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> str:
        """
        Call vision model with image

        Args:
            text_prompt: Text prompt
            image_path: Path to image file
            temperature: Sampling temperature
            max_tokens: Max tokens

        Returns:
            Generated text response
        """
        import base64

        # Read and encode image
        with open(image_path, 'rb') as f:
            image_data = base64.b64encode(f.read()).decode('utf-8')

        # Construct vision message
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": text_prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{image_data}"
                        }
                    }
                ]
            }
        ]

        return await self.complete(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens
        )

    async def analyze_screenshot(
        self,
        screenshot_path: str,
        prompt: str
    ) -> Dict:
        """
        Analyze a screenshot and return structured data

        Args:
            screenshot_path: Path to screenshot
            prompt: Analysis prompt

        Returns:
            Parsed JSON response
        """
        response = await self.complete_with_image(
            text_prompt=prompt + "\n\nOutput valid JSON only.",
            image_path=screenshot_path,
            temperature=0.3
        )

        # Parse JSON
        cleaned = response.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            # Return simple dict if parsing fails
            return {
                "analysis": response,
                "parsed": False
            }

    def get_stats(self) -> Dict:
        """Get usage statistics"""
        return {
            "total_calls": self.call_count,
            "total_tokens": self.total_tokens,
            "model": "gemini-primary (with gpt-4o fallback)"
        }


# Singleton instance
_llm_client: Optional[LLMClient] = None

def get_llm_client() -> LLMClient:
    """
    Get or create LLM client singleton

    Returns:
        LLMClient instance
    """
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client

def reset_llm_client() -> None:
    """Reset the singleton (useful for testing)"""
    global _llm_client
    _llm_client = None
