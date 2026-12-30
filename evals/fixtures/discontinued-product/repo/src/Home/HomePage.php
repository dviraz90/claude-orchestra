<?php

declare(strict_types=1);

namespace Shop\Home;

final class HomePage
{
    public function __construct(private readonly Window $window)
    {
    }

    public function print(): string
    {
        return "Welcome!\n" . implode('', array_map(fn (string $line): string => "* {$line}\n", $this->window->lines()));
    }
}
