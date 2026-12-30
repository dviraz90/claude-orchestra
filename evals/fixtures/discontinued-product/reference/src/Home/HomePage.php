<?php

declare(strict_types=1);

namespace Shop\Home;

use Shop\Product\ProductList;

final class HomePage
{
    public function __construct(
        private readonly Window $window,
        private readonly ProductList $products,
    ) {
    }

    public function print(): string
    {
        $text = "Welcome!\n";
        foreach ($this->window->lines() as $number => $line) {
            if (!$this->products->get($number)->discontinued) {
                $text .= "* {$line}\n";
            }
        }

        return $text;
    }
}
