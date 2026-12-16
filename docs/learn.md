# Learn

You need to tell two bottles apart, keep their instructions straight and remember what went into a mix. The local API stores label information and recipes so you can look them up again. Start with the [Quick start](../README.md#quick-start).

## Health check

Before entering data, check that the server answers. A health check tests the application route. An OK response from [`GET /health`](reference.md#get-health) does not test a database write. Next, decide where records belong.

## Storage

Two development servers can show different records. Storage determines which database a server opens. For example, a server using [`DATABASE_URL`](reference.md#database_url) can open a separate test database. The following records live in that database.

## Product

Two brands can use the same name. A Product identifies a bottle by brand and name. For example, search the result of [`GET /products`](reference.md#get-products) for both values. Use the bottle's instructions to choose a dilution.

### Nutrient analysis

Two bottles can show identical numbers on different reporting bases. A nutrient analysis records the N, P and K percentages and their basis. For example, a 9-3-6 label reported as oxides needs the oxide basis. Check the [input rules](product.md#1-shape-api) before entering fertilizer data.

## Label direction

A bottle can give different amounts for soil and leaves. For a [Product](#product), a Label direction pairs an application with the manufacturer's instructions. For example, select the soil instruction for a root application. Compare the [fields](product.md#1-shape-api) before choosing an amount.

## Label dose

An amount alone leaves the dilution unclear. A Label dose relates it to the water volume in a [Label direction](#label-direction). For example, 1 ml per litre means 2 ml for two litres. See [how to save the instructions](guides.md#register-a-product).

## Label extraction

Transcribing a dense label can introduce errors. A Label extraction records what the reader could identify. An unreadable number can remain unknown. Check the result against the original before accepting a suggestion.

## Label draft

A transcription may need corrections. A Label draft turns the [Label extraction](#label-extraction) into a proposed [Product](#product). For example, [`POST /products/draft`](reference.md#post-productsdraft) can return a proposed name for review without saving it.

### Draft problem

A missing field can prevent confirmation. A Draft problem identifies the field to correct. For example, supply a missing brand before [registering the Product](guides.md#register-a-product).

<details>
<summary>When photos leave the server</summary>

The reader sends images to an external provider. Check the [credential](reference.md#anthropic_api_key) and [model](reference.md#label_model) before sending any image. Live calls may cost money.

</details>

## Growing medium

Cup sizes change between batches. A Growing medium describes a growing method and ingredients in relative parts. Two parts bark to one part perlite works with either cups or scoops. [Save a recipe](guides.md#save-a-growing-medium) to look up the proportions later.
