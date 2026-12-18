/* Every mission (/missions/) and All missions (/missions/all/) became Search (/search/). Their pages are just this:
   old links go on to Search with their ?q=, ?pack= and #search kept (tools/build_pages.py writes them). */
location.replace("/search/" + location.search + location.hash);
