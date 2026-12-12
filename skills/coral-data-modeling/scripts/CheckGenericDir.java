package gov.lbl.enigma.app;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

import com.fasterxml.jackson.databind.ObjectMapper;

import us.kbase.genericsutil.GenericsUtilCommon;
import us.kbase.kbasegenerics.DimensionContext;
import us.kbase.kbasegenerics.HNDArray;
import us.kbase.kbasegenerics.NDArray;
import us.kbase.kbasegenerics.TypedValue;
import us.kbase.kbasegenerics.TypedValues;

import static us.kbase.genericsutil.GenericsUtilCommon.PRINT_BRIEF;
import static us.kbase.genericsutil.GenericsUtilCommon.PRINT_OREF;
import static us.kbase.genericsutil.GenericsUtilCommon.getRefLinks;
import static us.kbase.genericsutil.GenericsUtilCommon.validate;

/** Check a CORAL generic ndarray (brick JSON) against the ontology files in a given directory. */
public class CheckGenericDir {
    public static void main(String[] argv) {
        try {
            // argv: <ontology directory> <brick.json>
            if (argv.length != 2) {
                System.out.println("usage: CheckGenericDir <ontology directory> <brick.json>");
                System.exit(2);
            }
            String[] names = {"enigma_specific_ontology.obo", "data_type_ontology.obo", "chebi.obo",
                              "context_measurement_ontology.obo", "unit_standalone.obo", "aro.obo", "mibig.obo",
                              "robertson_soil_behavior_type.obo", "geochip_functional_gene_category.obo"};
            List<String> paths = new ArrayList<String>();
            for (String name : names) {
                File obo = new File(argv[0], name);
                if (!obo.exists()) {
                    throw new Exception("ontology file missing: " + obo.getPath());
                }
                paths.add(obo.getPath());
            }
            new GenericsUtilCommon(paths);

            ObjectMapper mapper = new ObjectMapper();
            File file = new File(argv[1]);
            HNDArray hnda;
            try {
                hnda = mapper.readValue(file, HNDArray.class);
            } catch (Exception heterogeneousError) {
                NDArray nda = mapper.readValue(file, NDArray.class);
                hnda = GenericsUtilCommon.makeHNDArray(nda);
            }

            if (hnda.getArrayContext() != null) {
                for (TypedValue value : hnda.getArrayContext()) {
                    System.out.println("property: " + GenericsUtilCommon.toString(value, PRINT_OREF));
                    validate(value);
                }
            }
            int expectedSize = 1;
            for (DimensionContext dimension : hnda.getDimContext()) {
                System.out.println("dim: " + GenericsUtilCommon.toString(dimension.getDataType(), PRINT_OREF));
                for (TypedValues values : dimension.getTypedValues()) {
                    String rendered = GenericsUtilCommon.toString(values, PRINT_OREF);
                    System.out.println("dim_var: " + rendered);
                    if (rendered.indexOf("; ") > -1) {
                        System.out.println("composite_microtype: " + GenericsUtilCommon.toString(values, PRINT_BRIEF));
                    }
                }
                validate(dimension);
                int size = (int) dimension.getSize().longValue();
                expectedSize *= size;
                System.out.println("dim_size: " + size);
            }
            for (TypedValues values : hnda.getTypedValues()) {
                String rendered = GenericsUtilCommon.toString(values, PRINT_OREF);
                System.out.println("data_var: " + rendered);
                if (rendered.indexOf("; ") > -1) {
                    System.out.println("composite_microtype: " + GenericsUtilCommon.toString(values, PRINT_BRIEF));
                }
                validate(values, expectedSize);
            }
            if (getRefLinks(hnda) == null) {
                throw new Exception("Generic has no references; data islands not allowed.");
            }
            System.out.println("Generic is OK!");
        } catch (Exception error) {
            System.out.println("Exception: " + error.getMessage());
            error.printStackTrace();
            System.exit(1);
        }
    }
}
