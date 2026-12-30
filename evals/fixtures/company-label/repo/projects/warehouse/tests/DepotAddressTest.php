<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use PHPUnit\Framework\TestCase;
use Warehouse\DepotAddress;

final class DepotAddressTest extends TestCase
{
    public function testIsInPortside(): void
    {
        self::assertSame('Portside', (new DepotAddress())->address()->town);
    }
}
