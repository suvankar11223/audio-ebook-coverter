import {build} from 'esbuild';
await build({stdin:{contents:"export {createClient} from '@supabase/supabase-js';",resolveDir:process.cwd()},bundle:true,platform:'browser',format:'iife',globalName:'SupabaseSDK',outfile:'app/static/vendor/supabase.js',minify:true,legalComments:'eof'});
