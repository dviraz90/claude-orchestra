<?php

declare(strict_types=1);

namespace Shop\Http;

final class Request
{
    /**
     * @param int $customerId the customer who is signed in
     * @param array<string, string> $query
     */
    public function __construct(public readonly int $customerId, public readonly array $query = [])
    {
    }
}
