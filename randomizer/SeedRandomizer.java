/*
 * SeedRandomizer - tiny CLI wrapper around UPR-ZX that takes an explicit seed.
 *
 * UPR-ZX's built-in `cli` mode does not accept a seed flag; it always picks
 * a fresh seed via RandomSource.pickSeed(). This wrapper replicates the
 * minimum setup needed to call Randomizer's 3-arg randomize(filename, log, seed)
 * directly, producing a deterministic ROM for any keeper seed.
 *
 * Usage:
 *   java -cp PokeRandoZX.jar:. SeedRandomizer <seed> <input_rom> <output_rom> <settings.rnqs>
 *
 * Compile (one-time, from this directory):
 *   javac -cp PokeRandoZX.jar SeedRandomizer.java
 */

import com.dabomstew.pkrandom.FileFunctions;
import com.dabomstew.pkrandom.RandomSource;
import com.dabomstew.pkrandom.Randomizer;
import com.dabomstew.pkrandom.Settings;
import com.dabomstew.pkrandom.romhandlers.Gen1RomHandler;
import com.dabomstew.pkrandom.romhandlers.Gen2RomHandler;
import com.dabomstew.pkrandom.romhandlers.Gen3RomHandler;
import com.dabomstew.pkrandom.romhandlers.Gen4RomHandler;
import com.dabomstew.pkrandom.romhandlers.Gen5RomHandler;
import com.dabomstew.pkrandom.romhandlers.Gen6RomHandler;
import com.dabomstew.pkrandom.romhandlers.Gen7RomHandler;
import com.dabomstew.pkrandom.romhandlers.RomHandler;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.PrintStream;
import java.util.ResourceBundle;

public class SeedRandomizer {

    public static void main(String[] args) {
        if (args.length < 4 || args.length > 5) {
            System.err.println("usage: java SeedRandomizer <seed> <input_rom> <output_rom> <settings.rnqs> [log_file]");
            System.exit(2);
        }

        long seed;
        try {
            seed = Long.parseLong(args[0]);
        } catch (NumberFormatException e) {
            System.err.println("seed must be a decimal long: " + args[0]);
            System.exit(2);
            return;
        }
        String inputRom = args[1];
        String outputRom = args[2];
        String settingsPath = args[3];
        String logPath = args.length == 5 ? args[4] : null;

        try {
            Settings settings;
            try (FileInputStream fis = new FileInputStream(settingsPath)) {
                settings = Settings.read(fis);
            }
            // CliRandomizer / GUI both attach custom names after reading the
            // settings file. Without this the randomizer NPEs the moment any
            // 'randomize names' option is enabled.
            settings.setCustomNames(FileFunctions.getCustomNames());

            File romFile = new File(inputRom);
            if (!romFile.isFile()) {
                System.err.println("input ROM not found: " + inputRom);
                System.exit(3);
                return;
            }

            RomHandler.Factory[] factories = new RomHandler.Factory[]{
                new Gen1RomHandler.Factory(),
                new Gen2RomHandler.Factory(),
                new Gen3RomHandler.Factory(),
                new Gen4RomHandler.Factory(),
                new Gen5RomHandler.Factory(),
                new Gen6RomHandler.Factory(),
                new Gen7RomHandler.Factory(),
            };

            RomHandler romHandler = null;
            for (RomHandler.Factory rhf : factories) {
                if (rhf.isLoadable(romFile.getAbsolutePath())) {
                    romHandler = rhf.create(RandomSource.instance());
                    break;
                }
            }
            if (romHandler == null) {
                System.err.println("no ROM handler matched (file may be wrong gen or corrupt): " + inputRom);
                System.exit(4);
                return;
            }

            if (!romHandler.loadRom(romFile.getAbsolutePath())) {
                System.err.println("failed to load ROM: " + inputRom);
                System.exit(5);
                return;
            }

            ResourceBundle bundle = ResourceBundle.getBundle("com/dabomstew/pkrandom/newgui/Bundle");

            PrintStream log;
            if (logPath != null) {
                log = new PrintStream(new FileOutputStream(logPath), false, "UTF-8");
            } else {
                log = new PrintStream(new ByteArrayOutputStream());
            }

            Randomizer randomizer = new Randomizer(settings, romHandler, bundle, false);
            int checkValue = randomizer.randomize(outputRom, log, seed);
            log.close();

            System.out.println("OK seed=" + seed + " checkValue=" + checkValue + " output=" + outputRom);
        } catch (Throwable t) {
            System.err.println("randomization failed: " + t.getClass().getName() + ": " + t.getMessage());
            t.printStackTrace(System.err);
            System.exit(1);
        }
    }
}
