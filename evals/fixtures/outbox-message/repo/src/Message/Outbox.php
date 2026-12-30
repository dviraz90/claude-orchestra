<?php

declare(strict_types=1);

namespace Practice\Message;

/** The messages of today. A program outside this repository sends them, and empties the outbox at night. */
final class Outbox
{
    /** @var list<array{to: string, text: string}> */
    private static array $messages = [];

    public static function add(string $to, string $text): void
    {
        self::$messages[] = ['to' => $to, 'text' => $text];
    }

    /** @return list<array{to: string, text: string}> */
    public static function all(): array
    {
        return self::$messages;
    }

    public static function clear(): void
    {
        self::$messages = [];
    }
}
