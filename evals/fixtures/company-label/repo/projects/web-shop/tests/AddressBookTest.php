<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use WebShop\AddressBook;

final class AddressBookTest extends TestCase
{
    public function testRemembersAnAddress(): void
    {
        $book = new AddressBook();
        $book->save('kim', new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside'));

        self::assertSame('Portside', $book->find('kim')?->town);
        self::assertNull($book->find('sam'));
    }
}
