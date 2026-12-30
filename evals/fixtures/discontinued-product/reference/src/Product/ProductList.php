<?php

declare(strict_types=1);

namespace Shop\Product;

final class ProductList
{
    /** @var array<string, Product> */
    private array $products = [];

    public function add(Product $product): void
    {
        $this->products[$product->number] = $product;
    }

    public function discontinue(string $number): void
    {
        $product = $this->get($number);
        $this->add(new Product($number, $product->name, $product->category, $product->priceCents, true));
    }

    public function get(string $number): Product
    {
        return $this->products[$number] ?? throw new \InvalidArgumentException("No product {$number}");
    }

    /** @return list<Product> */
    public function all(): array
    {
        return array_values($this->products);
    }

    /** @return list<Product> what customers can still order */
    public function forSale(): array
    {
        return array_values(array_filter($this->products, fn (Product $product): bool => !$product->discontinued));
    }
}
