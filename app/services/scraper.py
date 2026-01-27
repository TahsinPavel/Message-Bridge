"""Website scraper service for product extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.product import ProductIn

logger = get_logger()


@dataclass
class ScrapedProduct:
    """Raw scraped product data."""

    name: str
    price: str | None = None
    description: str | None = None
    url: str | None = None
    image_url: str | None = None
    variants: dict[str, list[str]] | None = None


class ScraperService:
    """Service for scraping products from e-commerce websites."""

    # Common CSS selectors for product data
    DEFAULT_SELECTORS = {
        "product_container": [
            ".product-card",
            ".product-item",
            ".product",
            "[data-product]",
            ".grid-item",
            ".woocommerce-loop-product__title",
        ],
        "name": [
            ".product-title",
            ".product-name",
            "h2.title",
            "h3.title",
            "[data-product-name]",
            ".woocommerce-loop-product__title",
        ],
        "price": [
            ".price",
            ".product-price",
            "[data-product-price]",
            ".woocommerce-Price-amount",
            ".amount",
        ],
        "description": [
            ".product-description",
            ".description",
            "[data-product-description]",
            ".short-description",
        ],
        "link": [
            "a.product-link",
            "a[href*='/product']",
            "a[href*='/products/']",
            ".product-title a",
            "a",
        ],
    }

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._settings = get_settings()
        self._client = client

    def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            return httpx.AsyncClient(
                timeout=self._settings.scraper_timeout_seconds,
                follow_redirects=True,
                headers={"User-Agent": self._settings.scraper_user_agent},
            )
        return self._client

    def _extract_price(self, text: str) -> str | None:
        """Extract price from text, handling various formats."""
        if not text:
            return None
        
        # Clean and extract numeric price
        text = text.strip()
        # Match common price patterns
        patterns = [
            r"[\$\€\£\৳]?\s*[\d,]+\.?\d*",
            r"[\d,]+\.?\d*\s*(?:BDT|USD|EUR|GBP|TK|৳)",
            r"(?:BDT|USD|EUR|GBP|TK|৳)\s*[\d,]+\.?\d*",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group().strip()
        
        return text if any(c.isdigit() for c in text) else None

    def _find_element(self, soup: Tag, selectors: list[str]) -> Tag | None:
        """Find first matching element from a list of selectors."""
        for selector in selectors:
            try:
                element = soup.select_one(selector)
                if element:
                    return element
            except Exception:
                continue
        return None

    def _get_text(self, element: Tag | None) -> str | None:
        """Safely extract text from an element."""
        if element is None:
            return None
        return element.get_text(strip=True) or None

    def _get_href(self, element: Tag | None, base_url: str) -> str | None:
        """Safely extract and resolve href from an element."""
        if element is None:
            return None
        href = element.get("href")
        if href:
            return urljoin(base_url, str(href))
        return None

    async def scrape_website(
        self,
        url: str,
        max_products: int = 100,
        custom_selectors: dict[str, str] | None = None,
    ) -> list[ScrapedProduct]:
        """Scrape products from a website URL."""
        products: list[ScrapedProduct] = []
        
        client = self._get_client()
        created_here = self._client is None
        
        try:
            # Fetch the page
            logger.info(f"Scraping URL: {url}")
            resp = await client.get(url)
            resp.raise_for_status()
            
            soup = BeautifulSoup(resp.text, "lxml")
            
            # Merge custom selectors with defaults
            selectors = {**self.DEFAULT_SELECTORS}
            if custom_selectors:
                for key, value in custom_selectors.items():
                    if key in selectors:
                        selectors[key] = [value] + selectors[key]
            
            # Find product containers
            product_elements: list[Tag] = []
            for selector in selectors["product_container"]:
                try:
                    found = soup.select(selector)
                    if found:
                        product_elements.extend(found)
                        if len(product_elements) >= max_products:
                            break
                except Exception:
                    continue
            
            # Deduplicate while preserving order
            seen: set[int] = set()
            unique_elements: list[Tag] = []
            for el in product_elements:
                el_id = id(el)
                if el_id not in seen:
                    seen.add(el_id)
                    unique_elements.append(el)
            
            product_elements = unique_elements[:max_products]
            
            if not product_elements:
                logger.warning(f"No product containers found on {url}")
                # Fallback: try to extract from entire page
                return await self._fallback_extraction(soup, url, max_products)
            
            # Extract product data
            for element in product_elements:
                try:
                    name_el = self._find_element(element, selectors["name"])
                    name = self._get_text(name_el)
                    
                    if not name:
                        continue
                    
                    price_el = self._find_element(element, selectors["price"])
                    price = self._extract_price(self._get_text(price_el) or "")
                    
                    desc_el = self._find_element(element, selectors["description"])
                    description = self._get_text(desc_el)
                    
                    link_el = self._find_element(element, selectors["link"])
                    product_url = self._get_href(link_el, url)
                    
                    products.append(ScrapedProduct(
                        name=name,
                        price=price,
                        description=description,
                        url=product_url,
                    ))
                    
                except Exception as e:
                    logger.warning(f"Error extracting product: {e}")
                    continue
            
            logger.info(f"Scraped {len(products)} products from {url}")
            return products
            
        finally:
            if created_here:
                await client.aclose()

    async def _fallback_extraction(
        self,
        soup: BeautifulSoup,
        base_url: str,
        max_products: int,
    ) -> list[ScrapedProduct]:
        """Fallback extraction when standard selectors fail."""
        products: list[ScrapedProduct] = []
        
        # Look for any links that might be products
        links = soup.find_all("a", href=True)
        product_links = [
            link for link in links
            if any(keyword in str(link.get("href", "")).lower() 
                   for keyword in ["product", "item", "shop", "buy"])
        ]
        
        for link in product_links[:max_products]:
            text = link.get_text(strip=True)
            if text and len(text) > 3:
                products.append(ScrapedProduct(
                    name=text[:300],
                    url=urljoin(base_url, link["href"]),
                ))
        
        return products

    def to_product_in(self, scraped: ScrapedProduct) -> ProductIn:
        """Convert ScrapedProduct to ProductIn schema."""
        # Try to extract numeric price
        price_numeric: float | None = None
        if scraped.price:
            numbers = re.findall(r"[\d,]+\.?\d*", scraped.price)
            if numbers:
                try:
                    price_numeric = float(numbers[0].replace(",", ""))
                except ValueError:
                    pass
        
        return ProductIn(
            name=scraped.name,
            price=scraped.price,
            price_numeric=price_numeric,
            description=scraped.description,
            original_url=scraped.url,
            variants=scraped.variants,
            stock_status="in_stock",  # Default assumption
        )
