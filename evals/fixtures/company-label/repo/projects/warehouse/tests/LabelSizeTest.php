<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\LabelSize;

final class LabelSizeTest extends TestCase
{
    public function testGrowsWithTheLines(): void
    {
        self::assertSame(34, (new LabelSize())->height(new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside")));
    }
}
