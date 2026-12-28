<?php

declare(strict_types=1);

namespace Shop\Http;

final class Response
{
    public function __construct(public readonly int $status, public readonly string $body)
    {
    }
}
